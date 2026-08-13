"""Static and built-layout checks for the Windows embedded runtime."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]
RUNTIME = ROOT / "dist" / "windows" / "runtime"


def load_module(name: str, relative: str):
    module_path = ROOT / "packaging" / "windows" / relative
    spec = importlib.util.spec_from_file_location(name, module_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_runtime_has_embedded_python_and_isolated_pth() -> None:
    required = ["python.exe", "pythonw.exe", "python313.dll", "python313.zip", "python313._pth"]
    assert all((RUNTIME / name).is_file() for name in required)
    pth = (RUNTIME / "python313._pth").read_text(encoding="ascii").splitlines()
    assert "import site" in pth
    assert "Lib\\site-packages" in pth
    assert not any("ResearchTrace\\src" in line or "PYTHONPATH" in line for line in pth)


def test_runtime_manifest_matches_files() -> None:
    manifest = json.loads((RUNTIME / "manifest.json").read_text(encoding="utf-8-sig"))
    release_identity = json.loads(
        (ROOT / "dist" / "release-identity.json").read_text(encoding="utf-8-sig")
    )
    actual = {p.relative_to(RUNTIME).as_posix() for p in RUNTIME.rglob("*") if p.is_file()}
    listed = {item["path"] for item in manifest["files"]}
    assert listed <= actual
    assert actual - listed == {"manifest.json"}
    assert manifest["wheel_sha256"] == release_identity["wheel_sha256"]


def test_runtime_contains_installed_wheel_resources() -> None:
    package = RUNTIME / "Lib" / "site-packages" / "researchtrace"
    assert (package / "static" / "index.html").is_file()
    for number in range(1, 6):
        assert any((package / "storage" / "migrations" / "versions").glob(f"{number:03d}_*.py"))
    assert all(
        (RUNTIME / "launcher" / name).is_file()
        for name in ["launcher_support.py", "researchtrace_launcher.pyw", "researchtrace_stop.pyw"]
    )


def test_all_runtime_distribution_records_are_self_consistent() -> None:
    verifier = load_module("runtime_layout_records", "verify_runtime_records.py")
    result = verifier.verify_records(RUNTIME / "Lib" / "site-packages")
    assert result["distribution_count"] == 33
    assert result["record_file_count"] == 33
    assert result["missing_record_targets"] == 0
    assert result["record_hash_mismatches"] == 0
    assert result["record_size_mismatches"] == 0
    assert result["record_parse_errors"] == 0
    assert result["record_integrity"] is True


def test_locked_wheel_payload_matches_runtime_byte_for_byte() -> None:
    verifier = load_module("runtime_layout_provenance", "assemble_locked_runtime.py")
    provenance = json.loads(
        (ROOT / "dist" / "windows" / "windows-runtime-wheel-provenance.json").read_text(
            encoding="utf-8-sig"
        )
    )
    result = verifier.audit_existing_payload(provenance, RUNTIME / "Lib" / "site-packages")
    assert result["locked_wheel_count"] == 33
    assert result["third_party_payload_files"] == result["third_party_payload_byte_identical"]
    assert result["third_party_payload_modified"] == 0
    assert result["researchtrace_payload_modified"] == 0
