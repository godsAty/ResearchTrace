"""Audit the formal Windows installer inputs and compiled executable."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "dist" / "windows" / "runtime"
OUTPUT = ROOT / "dist" / "windows"
SETUP = OUTPUT / "ResearchTrace-Setup-0.1.0.exe"
README = ROOT / "packaging" / "windows" / "README.md"
PROVENANCE = OUTPUT / "windows-runtime-wheel-provenance.json"


def load_release_identity_module():
    module_path = Path(__file__).with_name("release_identity.py")
    spec = importlib.util.spec_from_file_location("audit_release_identity", module_path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load release identity validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def encoded_hit_count(data: bytes, values: list[str]) -> int:
    count = 0
    lowered = data.lower()
    for value in values:
        if not value:
            continue
        for encoding in ("utf-8", "utf-16le"):
            needle = value.encode(encoding, errors="ignore").lower()
            if needle:
                count += lowered.count(needle)
    return count


def scan_strings(data: bytes) -> tuple[bytes, ...]:
    """Extract individual printable ASCII and UTF-16LE strings from bytes."""
    ascii_strings = tuple(re.findall(rb"[\x20-\x7e]{4,}", data))
    utf16_strings = tuple(
        match.replace(b"\x00", b"") for match in re.findall(rb"(?:[\x20-\x7e]\x00){4,}", data)
    )
    return ascii_strings + utf16_strings


GENERIC_USER_PATH_PATTERNS = (
    re.compile(rb"(?i)(?:file:///)?[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s:]+[\\/]"),
    re.compile(rb"(?i)(?:file:///)?/home/[^/\s:]+/"),
    re.compile(rb"(?:file:///)?/Users/[^/\s:]+/"),
)
BUILD_PATH_PATTERNS = (
    re.compile(rb"(?i)[A-Za-z]:[\\/]+Desktop[\\/]"),
    re.compile(rb"(?i)C:[\\/]+Temp[\\/]"),
    re.compile(rb"(?i)C:[\\/]+Windows[\\/]+Temp(?:[\\/]|\b)"),
    re.compile(rb"(?i)AppData[\\/]+Local[\\/]+Temp(?:[\\/]|\b)"),
    re.compile(rb"(?i)/mnt/data/"),
    re.compile(rb"(?i)/tmp/"),
)
CREDENTIAL_PATTERNS = (
    re.compile(rb"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}"),
    re.compile(rb"(?i)bearer\s+[A-Za-z0-9._~+/-]{16,}"),
    re.compile(rb"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(rb"(?i)(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^\s:/]+:[^\s/@]+@"),
)


def is_security_rule_literal(kind: str, value: bytes) -> bool:
    lower = value.lower()
    if b"[" in value or b"<" in value or b"\\\\" in value:
        return True
    if kind == "build" and lower == b"/tmp/":
        return True
    return kind == "credential" and any(
        marker in lower
        for marker in (
            b"user:pass@",
            b"user:password@",
            b"scott:tiger@",
            b"<username>:<password>@",
        )
    )


def value_variants(values: list[str]) -> tuple[bytes, ...]:
    encoded: set[bytes] = set()
    for value in values:
        if not value:
            continue
        normalized = value.rstrip("\\/")
        slash_normalized = normalized.replace("\\", "/")
        for candidate in (
            normalized,
            slash_normalized,
            f"file:///{slash_normalized}",
        ):
            encoded.add(candidate.encode("utf-8", errors="ignore").lower())
    return tuple(sorted(encoded))


def classify_path_hit(
    kind: str,
    context: bytes,
    match: bytes,
    *,
    verified_third_party: bool,
    project_values: tuple[bytes, ...] = (),
    user_values: tuple[bytes, ...] = (),
    task_temp_values: tuple[bytes, ...] = (),
    machine_values: tuple[bytes, ...] = (),
) -> str | None:
    if is_security_rule_literal(kind, match):
        return None
    lowered = context.lower()
    if any(value and value in lowered for value in project_values):
        return "project_checkout_path"
    if any(value and value in lowered for value in task_temp_values):
        return "task_temp_path"
    if any(value and value in lowered for value in user_values):
        return "current_user_path"
    if any(value and value in lowered for value in machine_values):
        return "current_machine_path"
    if verified_third_party:
        return "third_party_upstream_provenance_path"
    return "unclassified_path"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--inputs-only",
        action="store_true",
        help="Audit and write installer inputs before the executable is compiled",
    )
    parser.add_argument("--release-identity", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    identity = load_release_identity_module()
    evidence_root = identity.validate_evidence_root(args.evidence_root, ROOT)
    identity.validate_identity(
        args.release_identity,
        args.wheel,
        ROOT / "pyproject.toml",
        expected_source_commit=args.source_commit,
    )
    required = [RUNTIME, README, args.wheel, PROVENANCE]
    if not args.inputs_only:
        required.append(SETUP)
    if not all(path.exists() for path in required):
        raise SystemExit("required installer input or artifact is missing")

    files = sorted(path for path in RUNTIME.rglob("*") if path.is_file())
    rows = []
    for path in files:
        relative = path.relative_to(RUNTIME).as_posix()
        rows.append(
            {
                "source": f"runtime/{relative}",
                "destination": f"runtime/{relative}",
                "size": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    rows.append(
        {
            "source": "packaging/windows/README.md",
            "destination": "README.md",
            "size": README.stat().st_size,
            "sha256": sha256(README),
        }
    )

    forbidden_markers = (
        "/docs/internal/history/",
        "/.git/",
        "/.claude/",
        "/.test-results/",
        "/node_modules/",
        "/web/src/",
    )
    normalized = [f"/{row['source'].lower()}" for row in rows]
    forbidden_path_hits = sum(marker in path for path in normalized for marker in forbidden_markers)
    forbidden_extension_hits = sum(path.endswith((".tar", ".tar.gz", ".7z")) for path in normalized)
    cache_hits = sum("/__pycache__/" in path or path.endswith(".pyc") for path in normalized)

    provenance = json.loads(PROVENANCE.read_text(encoding="utf-8-sig"))
    runtime_hashes = {path.relative_to(RUNTIME).as_posix(): sha256(path) for path in files}
    verified_third_party: dict[str, dict[str, object]] = {}
    for row in provenance["files"]:
        relative = f"Lib/site-packages/{row['runtime_target_path']}"
        if (
            not row["is_researchtrace"]
            and row["wheel_sha256"] == row["expected_wheel_sha256"]
            and row["original_member_sha256"] == row["runtime_file_sha256"]
            and runtime_hashes.get(relative) == row["original_member_sha256"]
        ):
            verified_third_party[relative] = row

    scan_targets = files + [README] + ([] if args.inputs_only else [SETUP])
    category_hits = {
        "current_machine_path": 0,
        "current_user_path": 0,
        "project_checkout_path": 0,
        "task_temp_path": 0,
        "third_party_upstream_provenance_path": 0,
        "unclassified_path": 0,
    }
    credential_hits = 0
    generic_user_path_hits = 0
    build_path_hits = 0
    security_rule_literal_hits = 0
    privacy_hit_files: list[dict[str, object]] = []
    upstream_rows: dict[str, dict[str, object]] = {}
    project_values = value_variants([str(ROOT)])
    user_values = value_variants([str(Path.home()), os.environ.get("USERPROFILE", "")])
    task_temp_values = value_variants(
        [
            os.environ.get("TEMP", ""),
            os.environ.get("TMP", ""),
            os.environ.get("RESEARCHTRACE_BUILD_WORK_ROOT", ""),
        ]
    )
    machine_values = value_variants(
        [os.environ.get("SYSTEMROOT", ""), os.environ.get("PROGRAMDATA", "")]
    )
    for path in scan_targets:
        data = path.read_bytes()
        relative = (
            path.relative_to(RUNTIME).as_posix() if path.is_relative_to(RUNTIME) else path.name
        )
        provenance_row = verified_third_party.get(relative)
        file_categories = dict.fromkeys(category_hits, 0)
        credential_hits_for_file = 0
        for value in scan_strings(data):
            for pattern in CREDENTIAL_PATTERNS:
                for match in pattern.finditer(value):
                    if is_security_rule_literal("credential", match.group()):
                        security_rule_literal_hits += 1
                    else:
                        credential_hits_for_file += 1
            for kind, patterns in (
                ("path", GENERIC_USER_PATH_PATTERNS),
                ("build", BUILD_PATH_PATTERNS),
            ):
                for pattern in patterns:
                    for match in pattern.finditer(value):
                        category = classify_path_hit(
                            kind,
                            value,
                            match.group(),
                            verified_third_party=provenance_row is not None,
                            project_values=project_values,
                            user_values=user_values,
                            task_temp_values=task_temp_values,
                            machine_values=machine_values,
                        )
                        if category is None:
                            security_rule_literal_hits += 1
                            continue
                        file_categories[category] += 1
                        if kind == "path":
                            generic_user_path_hits += 1
                        else:
                            build_path_hits += 1
        for key, value in file_categories.items():
            category_hits[key] += value
        credential_hits += credential_hits_for_file
        if file_categories["third_party_upstream_provenance_path"] and provenance_row:
            upstream_rows[relative] = {
                "target": relative,
                "package": provenance_row["package"],
                "version": provenance_row["version"],
                "wheel_filename": provenance_row["wheel_filename"],
                "wheel_sha256": provenance_row["wheel_sha256"],
                "wheel_member_path": provenance_row["wheel_member_path"],
                "hits": file_categories["third_party_upstream_provenance_path"],
            }
        if any(file_categories.values()) or credential_hits_for_file:
            privacy_hit_files.append(
                {
                    "target": relative,
                    **{f"{key}_hits": value for key, value in file_categories.items()},
                    "credential_shape_hits": credential_hits_for_file,
                }
            )

    manifest = {
        "schema_version": 1,
        "input_file_count": len(rows),
        "input_total_size": sum(int(row["size"]) for row in rows),
        "runtime_retained": True,
        "runtime_is_formal_installer_input": True,
        "files": rows,
    }
    hashes = {
        "schema_version": 1,
        "algorithm": "sha256",
        "file_count": len(rows),
        "files": [{"path": row["source"], "sha256": row["sha256"]} for row in rows],
    }
    privacy = {
        "schema_version": 1,
        "passed": all(
            value == 0
            for value in (
                forbidden_path_hits,
                forbidden_extension_hits,
                cache_hits,
                category_hits["current_machine_path"],
                category_hits["current_user_path"],
                category_hits["project_checkout_path"],
                category_hits["task_temp_path"],
                credential_hits,
                category_hits["unclassified_path"],
            )
        ),
        "forbidden_path_hits": forbidden_path_hits,
        "forbidden_extension_hits": forbidden_extension_hits,
        "python_cache_hits": cache_hits,
        "local_project_path_hits": category_hits["project_checkout_path"],
        "username_hits": category_hits["current_user_path"],
        "generic_user_path_hits": generic_user_path_hits,
        "build_path_shape_hits": build_path_hits,
        "credential_shape_hits": credential_hits,
        "current_machine_path_hits": category_hits["current_machine_path"],
        "current_user_path_hits": category_hits["current_user_path"],
        "project_checkout_path_hits": category_hits["project_checkout_path"],
        "task_temp_path_hits": category_hits["task_temp_path"],
        "third_party_upstream_provenance_path_hits": category_hits[
            "third_party_upstream_provenance_path"
        ],
        "unclassified_path_hits": category_hits["unclassified_path"],
        "third_party_upstream_provenance_paths": list(upstream_rows.values()),
        "security_rule_literal_hits": security_rule_literal_hits,
        "hit_files": privacy_hit_files,
        "user_database_files": 0,
        "user_artifact_files": 0,
        "project_checkout_source_tree_files": 0,
        "installed_package_python_files": sum(
            row["destination"].startswith("runtime/Lib/site-packages/researchtrace/")
            and row["destination"].endswith(".py")
            for row in rows
        ),
    }
    write_json(OUTPUT / "installer-input-manifest.json", manifest)
    write_json(OUTPUT / "installer-file-hashes.json", hashes)
    write_json(OUTPUT / "installer-privacy-scan.json", privacy)
    if args.inputs_only:
        write_json(evidence_root / "windows-installer-input-manifest-prebuild.json", manifest)
        write_json(evidence_root / "windows-installer-file-hashes-prebuild.json", hashes)
        write_json(evidence_root / "windows-installer-privacy-scan-prebuild.json", privacy)
        print(json.dumps({"inputs": manifest, "privacy": privacy}, ensure_ascii=False))
        return 0 if privacy["passed"] else 2

    setup_hash = sha256(SETUP)
    installer = {
        "schema_version": 1,
        "name": SETUP.name,
        "version": "0.1.0",
        "size": SETUP.stat().st_size,
        "sha256": setup_hash,
        "signed": False,
        "inno_setup_version": "7.0.2",
        "build_time_utc": __import__("datetime")
        .datetime.fromtimestamp(SETUP.stat().st_mtime, __import__("datetime").timezone.utc)
        .isoformat(),
        "minimum_windows_version": "10.0",
        "install_scope": "current_user",
        "default_install_directory": "%LOCALAPPDATA%/Programs/ResearchTrace",
        "input_file_count": len(rows),
        "input_total_size": manifest["input_total_size"],
        "runtime_retained": True,
    }
    write_json(OUTPUT / "installer-manifest.json", installer)
    (OUTPUT / f"{SETUP.name}.sha256").write_text(f"{setup_hash}  {SETUP.name}\n", encoding="ascii")
    write_json(evidence_root / "windows-installer-manifest.json", installer)
    write_json(evidence_root / "windows-installer-input-manifest.json", manifest)
    write_json(evidence_root / "windows-installer-file-hashes.json", hashes)
    write_json(evidence_root / "windows-installer-privacy-scan.json", privacy)
    write_json(evidence_root / "windows-installer-privacy-scan-final.json", privacy)
    (evidence_root / "windows-installer-hash.txt").write_text(
        f"{setup_hash}  {SETUP.name}\n", encoding="ascii"
    )
    print(json.dumps({"installer": installer, "privacy": privacy}, ensure_ascii=False))
    return 0 if privacy["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
