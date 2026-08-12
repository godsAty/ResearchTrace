"""The Windows audit handoff validator remains strict and read-only."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "verify_audit_handoff.py"
SPEC = importlib.util.spec_from_file_location("audit_handoff_test", MODULE_PATH)
assert SPEC and SPEC.loader
handoff = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = handoff
SPEC.loader.exec_module(handoff)


def test_manifest_row_verifier_accepts_exact_hash_and_size(tmp_path: Path) -> None:
    payload = b"auditable payload"
    target = tmp_path / "payload.bin"
    target.write_bytes(payload)
    rows = [
        {
            "path": "payload.bin",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
    ]
    assert handoff.verify_manifest_rows(rows, lambda value: tmp_path / value) == []


def test_manifest_row_verifier_detects_missing_hash_and_size(tmp_path: Path) -> None:
    target = tmp_path / "payload.bin"
    target.write_bytes(b"actual")
    rows = [
        {"path": "payload.bin", "size": 999, "sha256": "0" * 64},
        {"path": "missing.bin", "size": 0, "sha256": "0" * 64},
    ]
    result = handoff.verify_manifest_rows(rows, lambda value: tmp_path / value)
    assert result == ["size:payload.bin", "sha256:payload.bin", "missing:missing.bin"]


def test_handoff_script_contains_no_archive_creation_or_file_writes() -> None:
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert "zipfile" not in source
    assert "tarfile" not in source
    assert ".write_text(" not in source
    assert ".write_bytes(" not in source


def test_handoff_requires_explicit_release_identity_and_evidence_root() -> None:
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert 'parser.add_argument("--release-identity"' in source
    assert 'parser.add_argument("--evidence-root"' in source
    assert 'parser.add_argument("--source-commit"' in source
