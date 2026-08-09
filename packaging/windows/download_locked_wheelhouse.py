"""Download the Python 3.13 Windows runtime closure from uv.lock.

This fallback exists for build environments where pip's transport is forced
through an unavailable proxy. It uses only URLs and SHA-256 values already
locked in uv.lock and refuses every non-files.pythonhosted.org URL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 and earlier build hosts
    import tomli as tomllib  # type: ignore[no-redef]

PYTHON_VERSION = (3, 13, 2)


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def wheel_identity(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        metadata_names = [
            name for name in archive.namelist() if name.endswith(".dist-info/METADATA")
        ]
        if len(metadata_names) != 1:
            raise RuntimeError(f"Wheel must contain exactly one METADATA file: {path.name}")
        metadata = archive.read(metadata_names[0]).decode("utf-8", errors="strict")
    name_match = re.search(r"(?m)^Name:\s*(.+?)\s*$", metadata)
    version_match = re.search(r"(?m)^Version:\s*(.+?)\s*$", metadata)
    if not name_match or not version_match:
        raise RuntimeError(f"Wheel metadata lacks Name or Version: {path.name}")
    return canonical_name(name_match.group(1)), version_match.group(1)


def marker_atom(atom: str) -> bool:
    atom = atom.strip().strip("()")
    match = re.fullmatch(r"([a-z_]+)\s*(==|!=|<=|<|>=|>)\s*'([^']+)'", atom)
    if not match:
        raise ValueError(f"Unsupported lock marker atom: {atom}")
    name, operator, expected = match.groups()
    actuals = {
        "extra": "",
        "platform_machine": "AMD64",
        "platform_python_implementation": "CPython",
        "python_full_version": "3.13.2",
        "sys_platform": "win32",
    }
    if name not in actuals:
        raise ValueError(f"Unsupported lock marker variable: {name}")
    actual = actuals[name]
    if name == "python_full_version":
        left = tuple(int(piece) for piece in actual.split("."))
        right = tuple(int(piece) for piece in expected.split("."))
    else:
        left, right = actual, expected
    return {
        "==": left == right,
        "!=": left != right,
        "<": left < right,
        "<=": left <= right,
        ">": left > right,
        ">=": left >= right,
    }[operator]


def marker_applies(marker: str | None) -> bool:
    if not marker:
        return True
    return any(
        all(marker_atom(atom) for atom in branch.split(" and ")) for branch in marker.split(" or ")
    )


def wheel_rank(filename: str) -> int | None:
    lower = filename.lower()
    if not lower.endswith(".whl"):
        return None
    if lower.endswith("-cp313-cp313-win_amd64.whl"):
        return 0
    abi3 = re.search(r"-cp(\d+)-abi3-win_amd64\.whl$", lower)
    if abi3 and int(abi3.group(1)) <= 313:
        return 10 + (313 - int(abi3.group(1)))
    if lower.endswith("-py3-none-any.whl") or lower.endswith("-py2.py3-none-any.whl"):
        return 100
    return None


def runtime_closure(
    lock: dict[str, object], roots: list[str] | None = None
) -> list[dict[str, object]]:
    packages = {str(package["name"]): package for package in lock["package"]}  # type: ignore[index]
    selected: set[str] = set()
    root_names = roots or ["researchtrace"]
    queue: list[tuple[str, tuple[str, ...]]] = [(name, ()) for name in root_names]
    while queue:
        name, extras = queue.pop(0)
        if name in selected:
            continue
        selected.add(name)
        package = packages[name]
        dependencies = list(package.get("dependencies", []))  # type: ignore[union-attr]
        optional = package.get("optional-dependencies", {})  # type: ignore[union-attr]
        for extra in extras:
            dependencies.extend(optional.get(extra, []))
        for dependency in dependencies:
            if not marker_applies(dependency.get("marker")):
                continue
            queue.append((str(dependency["name"]), tuple(dependency.get("extra", []))))
    if "researchtrace" in selected:
        selected.remove("researchtrace")
    return [packages[name] for name in sorted(selected)]


def choose_wheel(package: dict[str, object]) -> dict[str, object]:
    candidates = []
    for wheel in package.get("wheels", []):
        filename = Path(urllib.parse.urlparse(str(wheel["url"])).path).name
        rank = wheel_rank(filename)
        if rank is not None:
            candidates.append((rank, filename, wheel))
    if not candidates:
        raise RuntimeError(
            f"No compatible binary wheel in uv.lock for {package['name']} {package['version']}"
        )
    return min(candidates, key=lambda item: (item[0], item[1]))[2]


def download(url: str, target: Path) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "files.pythonhosted.org":
        raise RuntimeError(f"Refusing unauthorized download URL: {url}")
    request = urllib.request.Request(
        url, headers={"User-Agent": "ResearchTrace-Windows-Builder/0.1"}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=60) as response, target.open("wb") as stream:
        if urllib.parse.urlparse(response.geturl()).hostname != "files.pythonhosted.org":
            raise RuntimeError(f"Refusing redirected download URL: {response.geturl()}")
        shutil.copyfileobj(response, stream)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Validate an already populated wheelhouse without network access",
    )
    parser.add_argument("--root", action="append")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    lock = tomllib.loads(args.lock.read_text(encoding="utf-8"))
    args.wheelhouse.mkdir(parents=True, exist_ok=True)
    closure = runtime_closure(lock, args.root)
    if args.plan_only:
        plan = []
        for package in closure:
            wheel = choose_wheel(package)
            plan.append(
                {
                    "name": package["name"],
                    "version": package["version"],
                    "url": wheel["url"],
                    "filename": Path(urllib.parse.urlparse(str(wheel["url"])).path).name,
                    "sha256": str(wheel["hash"]).removeprefix("sha256:"),
                    "size": wheel["size"],
                }
            )
        print(json.dumps(plan, ensure_ascii=False))
        return 0
    root_names = args.root or ["researchtrace"]
    packages = {canonical_name(str(package["name"])): package for package in lock["package"]}
    expected_rows = []
    if "researchtrace" in {canonical_name(name) for name in root_names}:
        local_name, local_version = wheel_identity(args.wheel)
        locked_local = packages.get(local_name)
        if not locked_local or str(locked_local["version"]) != local_version:
            raise RuntimeError("Local ResearchTrace Wheel identity does not match uv.lock")
        local_target = args.wheelhouse / args.wheel.name
        shutil.copy2(args.wheel, local_target)
        expected_rows.append(
            {
                "name": local_name,
                "version": local_version,
                "filename": local_target.name,
                "sha256": hashlib.sha256(local_target.read_bytes()).hexdigest(),
                "size": local_target.stat().st_size,
                "source": "local-audited-wheel",
            }
        )
    for package in closure:
        wheel = choose_wheel(package)
        url = str(wheel["url"])
        filename = Path(urllib.parse.urlparse(url).path).name
        target = args.wheelhouse / filename
        expected = str(wheel["hash"]).removeprefix("sha256:")
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            if args.offline:
                raise RuntimeError(f"Locked Wheel is absent or invalid in offline mode: {filename}")
            download(url, target)
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected or target.stat().st_size != int(wheel["size"]):
            raise RuntimeError(f"Locked hash or size mismatch for {filename}")
        actual_name, actual_version = wheel_identity(target)
        if actual_name != canonical_name(str(package["name"])) or actual_version != str(
            package["version"]
        ):
            raise RuntimeError(f"Locked Wheel identity mismatch for {filename}")
        expected_rows.append(
            {
                "name": actual_name,
                "version": actual_version,
                "filename": filename,
                "sha256": actual,
                "size": target.stat().st_size,
                "source": "uv.lock",
            }
        )
        print(f"LOCKED_WHEEL {package['name']} {package['version']} {filename} {actual}")
    actual_files = sorted(path.name for path in args.wheelhouse.iterdir() if path.is_file())
    expected_files = sorted(row["filename"] for row in expected_rows)
    unexpected = sorted(set(actual_files) - set(expected_files))
    missing = sorted(set(expected_files) - set(actual_files))
    sdist_count = sum(not name.lower().endswith(".whl") for name in actual_files)
    if unexpected or missing or sdist_count:
        raise RuntimeError(
            f"Wheelhouse mismatch: missing={missing}, unexpected={unexpected}, sdist_count={sdist_count}"
        )
    manifest = {
        "schema_version": 1,
        "target": {"python": "3.13.2", "platform": "win_amd64", "implementation": "CPython"},
        "lock_package_count": len(expected_rows),
        "sdist_count": sdist_count,
        "wheel_only": sdist_count == 0,
        "lock_consistency": not missing and not unexpected,
        "missing_locked_packages": missing,
        "unexpected_runtime_packages": unexpected,
        "version_mismatches": [],
        "packages": sorted(expected_rows, key=lambda row: row["name"]),
    }
    if args.manifest:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(
        json.dumps(
            {
                key: manifest[key]
                for key in (
                    "lock_package_count",
                    "missing_locked_packages",
                    "unexpected_runtime_packages",
                    "version_mismatches",
                    "sdist_count",
                    "wheel_only",
                    "lock_consistency",
                )
            },
            ensure_ascii=False,
        )
    )
    print(f"LOCKED_WHEEL_COUNT={len(expected_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
