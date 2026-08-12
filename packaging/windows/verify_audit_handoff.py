"""Read-only verification of the complete Windows audit handoff tree."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "dist" / "windows" / "runtime"
WINDOWS_DIST = ROOT / "dist" / "windows"
SETUP = WINDOWS_DIST / "ResearchTrace-Setup-0.1.0.exe"

REQUIRED_PATHS = (
    ".github",
    "packaging/windows",
    "src",
    "tests",
    "scripts",
    "docs",
    "web",
    "pyproject.toml",
    "uv.lock",
    "dist/windows/ResearchTrace-Setup-0.1.0.exe",
    "dist/windows/ResearchTrace-Setup-0.1.0.exe.sha256",
    "dist/windows/installer-manifest.json",
    "dist/windows/installer-input-manifest.json",
    "dist/windows/installer-file-hashes.json",
    "dist/windows/runtime",
    "dist/windows/runtime/manifest.json",
)

REQUIRED_EVIDENCE = (
    "windows-second-closure-baseline.json",
    "windows-platform-test-separation.json",
    "windows-no-powershell-test.json",
    "windows-ubuntu-ci-source-compatibility.json",
    "windows-runtime-record-integrity.json",
    "windows-runtime-record-details.json",
    "windows-runtime-wheel-provenance.json",
    "windows-third-party-payload-immutability.json",
    "windows-runtime-sanitizer-scope.json",
    "windows-runtime-sanitizer-tests.log",
    "windows-runtime-rebuild.log",
    "windows-runtime-layout-final.json",
    "windows-lock-runtime-consistency-final.json",
    "windows-installer-privacy-scan-final.json",
    "windows-upstream-provenance-paths.json",
    "windows-installer-rebuild-final.log",
    "windows-installer-old-new-hash-final.json",
    "windows-installer-manifest-final.json",
    "windows-installer-input-manifest-final.json",
    "windows-installer-file-hashes-final.json",
    "windows-installer-silent-install-final.log",
    "windows-installed-files-final.json",
    "windows-installed-runtime-final.json",
    "windows-installed-api-final.json",
    "windows-installed-spa-final.json",
    "windows-launcher-first-run-final.json",
    "windows-launcher-second-run-final.json",
    "windows-launcher-stop-final.json",
    "windows-loopback-binding-final.json",
    "windows-installer-uninstall-final.log",
    "windows-user-data-preservation-final.json",
    "windows-installer-reinstall-final.log",
    "windows-network-isolation-final.json",
    "windows-installer-second-closure-final-matrix.json",
    "windows-installer-second-closure-cleanup.json",
    "windows-audit-handoff-manifest.json",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_record_verifier():
    module_path = Path(__file__).with_name("verify_runtime_records.py")
    spec = importlib.util.spec_from_file_location("handoff_record_verifier", module_path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load runtime RECORD verifier")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_release_identity_module():
    module_path = Path(__file__).with_name("release_identity.py")
    spec = importlib.util.spec_from_file_location("handoff_release_identity", module_path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load release identity validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_manifest_rows(rows: list[dict[str, object]], source_resolver) -> list[str]:
    mismatches: list[str] = []
    seen: set[str] = set()
    for row in rows:
        relative = str(row.get("path", row.get("source", "")))
        if not relative or relative in seen:
            mismatches.append(f"duplicate-or-empty:{relative}")
            continue
        seen.add(relative)
        target = source_resolver(relative)
        if not target.is_file():
            mismatches.append(f"missing:{relative}")
            continue
        if target.stat().st_size != int(row["size"]):
            mismatches.append(f"size:{relative}")
        if sha256(target) != str(row["sha256"]):
            mismatches.append(f"sha256:{relative}")
    return mismatches


def verify_handoff(
    root: Path = ROOT,
    *,
    release_identity_path: Path,
    wheel: Path,
    evidence_root: Path,
    expected_source_commit: str,
) -> dict[str, object]:
    identity_module = load_release_identity_module()
    freeze = identity_module.validate_evidence_root(
        evidence_root, root, allow_historical_readonly=True
    )
    identity_module.validate_identity(
        release_identity_path,
        wheel,
        root / "pyproject.toml",
        expected_source_commit=expected_source_commit,
    )
    runtime = root / "dist" / "windows" / "runtime"
    windows_dist = root / "dist" / "windows"
    setup = windows_dist / SETUP.name
    missing_paths = [relative for relative in REQUIRED_PATHS if not (root / relative).exists()]
    missing_evidence = [name for name in REQUIRED_EVIDENCE if not (freeze / name).is_file()]
    invalid_json: list[str] = []
    if freeze.is_dir():
        for path in sorted(freeze.rglob("*.json")):
            try:
                json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                invalid_json.append(path.relative_to(freeze).as_posix())

    hash_mismatches: list[str] = []
    setup_hash = sha256(setup) if setup.is_file() else None
    sha_file = windows_dist / f"{SETUP.name}.sha256"
    if sha_file.is_file():
        expected = sha_file.read_text(encoding="ascii", errors="strict").split()[0].lower()
        if setup_hash != expected:
            hash_mismatches.append("setup-sha256-file")
    installer_manifest_path = windows_dist / "installer-manifest.json"
    if installer_manifest_path.is_file():
        installer_manifest = json.loads(installer_manifest_path.read_text(encoding="utf-8-sig"))
        if setup_hash != installer_manifest.get("sha256"):
            hash_mismatches.append("installer-manifest-setup")

    runtime_manifest_path = runtime / "manifest.json"
    if runtime_manifest_path.is_file():
        runtime_manifest = json.loads(runtime_manifest_path.read_text(encoding="utf-8-sig"))
        hash_mismatches.extend(
            f"runtime-manifest:{value}"
            for value in verify_manifest_rows(
                runtime_manifest["files"],
                lambda relative: runtime.joinpath(*relative.split("/")),
            )
        )
        actual_runtime = {
            path.relative_to(runtime).as_posix()
            for path in runtime.rglob("*")
            if path.is_file() and path.name != "manifest.json"
        }
        listed_runtime = {str(row["path"]) for row in runtime_manifest["files"]}
        if actual_runtime != listed_runtime:
            hash_mismatches.append("runtime-manifest-file-set")

    input_manifest_path = windows_dist / "installer-input-manifest.json"
    if input_manifest_path.is_file():
        input_manifest = json.loads(input_manifest_path.read_text(encoding="utf-8-sig"))

        def input_source(relative: str) -> Path:
            if relative.startswith("runtime/"):
                return windows_dist.joinpath(*relative.split("/"))
            return root.joinpath(*relative.split("/"))

        if runtime.is_dir():
            hash_mismatches.extend(
                f"installer-input:{value}"
                for value in verify_manifest_rows(input_manifest["files"], input_source)
            )
        else:
            hash_mismatches.append("installer-input-runtime-missing")
        if input_manifest.get("input_file_count") != len(input_manifest["files"]):
            hash_mismatches.append("installer-input-count")
        if input_manifest.get("input_total_size") != sum(
            int(row["size"]) for row in input_manifest["files"]
        ):
            hash_mismatches.append("installer-input-size")

    record_result: dict[str, object] = {"record_integrity": False}
    site_packages = runtime / "Lib" / "site-packages"
    if site_packages.is_dir():
        record_result = load_record_verifier().verify_records(site_packages)
        if not record_result["record_integrity"]:
            hash_mismatches.append("runtime-RECORD-integrity")

    result: dict[str, object] = {
        "schema_version": 1,
        "audit_handoff_complete": (
            not missing_paths
            and not missing_evidence
            and not invalid_json
            and not hash_mismatches
            and bool(record_result["record_integrity"])
            and freeze.is_dir()
            and any(freeze.iterdir())
        ),
        "freeze_exists": freeze.is_dir(),
        "freeze_nonempty": freeze.is_dir() and any(freeze.iterdir()),
        "missing_required_paths": len(missing_paths),
        "missing_required_evidence": len(missing_evidence),
        "invalid_json_files": len(invalid_json),
        "hash_mismatches": len(hash_mismatches),
        "record_integrity": bool(record_result["record_integrity"]),
        "missing_paths": missing_paths,
        "missing_evidence": missing_evidence,
        "invalid_json": invalid_json,
        "hash_mismatch_details": hash_mismatches,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Windows audit handoff verification")
    parser.add_argument("--release-identity", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    result = verify_handoff(
        release_identity_path=args.release_identity,
        wheel=args.wheel,
        evidence_root=args.evidence_root,
        expected_source_commit=args.source_commit,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["audit_handoff_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
