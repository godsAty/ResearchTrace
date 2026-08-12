"""Deterministically extract locked Wheels without rewriting their payload."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

BINARY_SUFFIXES = {".pyd", ".dll", ".so", ".obj", ".lib", ".exe"}


def load_release_identity_module():
    module_path = Path(__file__).with_name("release_identity.py")
    spec = importlib.util.spec_from_file_location("runtime_release_identity", module_path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load release identity validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def safe_member_path(value: str) -> PurePosixPath:
    if not value or "\\" in value:
        raise ValueError(f"invalid Wheel member path: {value!r}")
    member = PurePosixPath(value)
    if member.is_absolute() or any(part in {"", ".", ".."} for part in member.parts):
        raise ValueError(f"unsafe Wheel member path: {value!r}")
    return member


def wheel_identity(archive: zipfile.ZipFile) -> tuple[str, str]:
    metadata_names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
    if len(metadata_names) != 1:
        raise ValueError("Wheel must contain exactly one .dist-info/METADATA")
    metadata = archive.read(metadata_names[0]).decode("utf-8", errors="strict")
    name_match = re.search(r"(?m)^Name:\s*(.+?)\s*$", metadata)
    version_match = re.search(r"(?m)^Version:\s*(.+?)\s*$", metadata)
    if not name_match or not version_match:
        raise ValueError("Wheel METADATA lacks Name or Version")
    return canonical_name(name_match.group(1)), version_match.group(1)


def is_binary(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in BINARY_SUFFIXES


def is_source(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() == ".py"


def is_metadata(path: str) -> bool:
    return ".dist-info/" in path


def summarize_files(files: list[dict[str, object]]) -> dict[str, object]:
    third_party = [row for row in files if not row["is_researchtrace"]]
    researchtrace = [row for row in files if row["is_researchtrace"]]
    modified = [row for row in third_party if not row["byte_identical"]]
    return {
        "third_party_payload_files": len(third_party),
        "third_party_payload_byte_identical": sum(
            bool(row["byte_identical"]) for row in third_party
        ),
        "third_party_payload_modified": len(modified),
        "third_party_binary_modified": sum(
            is_binary(str(row["runtime_target_path"])) for row in modified
        ),
        "third_party_source_modified": sum(
            is_source(str(row["runtime_target_path"])) for row in modified
        ),
        "third_party_metadata_modified": sum(
            is_metadata(str(row["runtime_target_path"])) for row in modified
        ),
        "researchtrace_payload_files": len(researchtrace),
        "researchtrace_payload_byte_identical": sum(
            bool(row["byte_identical"]) for row in researchtrace
        ),
        "researchtrace_payload_modified": sum(
            not bool(row["byte_identical"]) for row in researchtrace
        ),
    }


def audit_existing_payload(provenance: dict[str, object], site_packages: Path) -> dict[str, object]:
    files: list[dict[str, object]] = []
    for source_row in provenance["files"]:  # type: ignore[index]
        row = dict(source_row)
        target = site_packages.joinpath(*PurePosixPath(str(row["runtime_target_path"])).parts)
        runtime_hash = sha256_file(target) if target.is_file() else None
        row["runtime_file_sha256"] = runtime_hash
        row["byte_identical"] = runtime_hash == row["original_member_sha256"]
        files.append(row)
    result = dict(provenance)
    result["files"] = files
    result.update(summarize_files(files))
    result["payload_immutability"] = (
        result["third_party_payload_modified"] == 0
        and result["researchtrace_payload_modified"] == 0
    )
    return result


def assemble(
    manifest_path: Path,
    wheelhouse: Path,
    site_packages: Path,
    release_identity_path: Path,
    formal_wheel_path: Path,
    pyproject_path: Path,
    expected_source_commit: str,
) -> dict[str, object]:
    release_identity = load_release_identity_module().validate_identity(
        release_identity_path,
        formal_wheel_path,
        pyproject_path,
        expected_source_commit=expected_source_commit,
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    packages = list(manifest["packages"])
    if len(packages) != 33:
        raise ValueError(f"expected 33 locked Wheels, found {len(packages)}")
    if any(site_packages.iterdir()):
        raise ValueError(f"site-packages must be empty: {site_packages}")

    files: list[dict[str, object]] = []
    target_origins: dict[str, dict[str, object]] = {}
    researchtrace_wheels = 0
    for package in packages:
        wheel_path = wheelhouse / package["filename"]
        if not wheel_path.is_file():
            raise FileNotFoundError(f"locked Wheel missing: {wheel_path.name}")
        actual_wheel_hash = sha256_file(wheel_path)
        expected_wheel_hash = str(package["sha256"])
        if actual_wheel_hash != expected_wheel_hash:
            raise ValueError(f"locked Wheel hash mismatch: {wheel_path.name}")
        is_researchtrace = canonical_name(str(package["name"])) == "researchtrace"
        if is_researchtrace:
            researchtrace_wheels += 1
            if (
                wheel_path.name != release_identity["wheel_filename"]
                or actual_wheel_hash != release_identity["wheel_sha256"]
                or wheel_path.stat().st_size != release_identity["wheel_size"]
            ):
                raise ValueError("formal ResearchTrace Wheel identity or hash changed")

        with zipfile.ZipFile(wheel_path) as archive:
            actual_name, actual_version = wheel_identity(archive)
            if actual_name != canonical_name(str(package["name"])):
                raise ValueError(f"Wheel name mismatch: {wheel_path.name}")
            if actual_version != str(package["version"]):
                raise ValueError(f"Wheel version mismatch: {wheel_path.name}")
            seen: set[str] = set()
            for info in archive.infolist():
                member = safe_member_path(info.filename.rstrip("/"))
                member_name = member.as_posix()
                if member_name in seen:
                    raise ValueError(f"duplicate Wheel member: {wheel_path.name}:{member_name}")
                seen.add(member_name)
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    raise ValueError(f"symbolic link Wheel member is not allowed: {member_name}")
                if info.is_dir():
                    site_packages.joinpath(*member.parts).mkdir(parents=True, exist_ok=True)
                    continue
                payload = archive.read(info)
                original_hash = sha256_bytes(payload)
                target = site_packages.joinpath(*member.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    if target.read_bytes() != payload:
                        origin = target_origins[member_name]
                        raise ValueError(
                            f"non-identical Wheel member collision: {origin['wheel_filename']} and {wheel_path.name}: {member_name}"
                        )
                else:
                    target.write_bytes(payload)
                    target_origins[member_name] = {
                        "wheel_filename": wheel_path.name,
                        "package": package["name"],
                    }
                runtime_hash = sha256_file(target)
                files.append(
                    {
                        "package": canonical_name(str(package["name"])),
                        "version": str(package["version"]),
                        "wheel_filename": wheel_path.name,
                        "wheel_sha256": actual_wheel_hash,
                        "expected_wheel_sha256": expected_wheel_hash,
                        "wheel_member_path": member_name,
                        "runtime_target_path": member_name,
                        "original_member_sha256": original_hash,
                        "runtime_file_sha256": runtime_hash,
                        "byte_identical": runtime_hash == original_hash,
                        "path_relocated": False,
                        "generated_metadata": False,
                        "is_researchtrace": is_researchtrace,
                    }
                )

    if researchtrace_wheels != 1:
        raise ValueError(f"expected one ResearchTrace Wheel, found {researchtrace_wheels}")
    result: dict[str, object] = {
        "schema_version": 1,
        "assembly_method": "deterministic-wheel-member-extraction",
        "locked_wheel_count": len(packages),
        "third_party_wheel_count": len(packages) - researchtrace_wheels,
        "researchtrace_wheel_count": researchtrace_wheels,
        "wheel_member_file_count": len(files),
        "path_relocations": 0,
        "generated_metadata_files": 0,
        "files": files,
    }
    result.update(summarize_files(files))
    result["payload_immutability"] = (
        result["third_party_payload_modified"] == 0
        and result["researchtrace_payload_modified"] == 0
    )
    if not result["payload_immutability"]:
        raise ValueError("Wheel payload changed during deterministic extraction")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--release-identity", type=Path, required=True)
    parser.add_argument("--formal-wheel", type=Path, required=True)
    parser.add_argument("--pyproject", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    args.site_packages.mkdir(parents=True, exist_ok=True)
    result = assemble(
        args.manifest,
        args.wheelhouse,
        args.site_packages,
        args.release_identity,
        args.formal_wheel,
        args.pyproject,
        args.source_commit,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "files"}, ensure_ascii=False
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
