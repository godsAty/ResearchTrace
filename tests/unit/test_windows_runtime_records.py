"""Strict validation for installed distribution RECORD files."""

from __future__ import annotations

import base64
import csv
import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "verify_runtime_records.py"
SPEC = importlib.util.spec_from_file_location("runtime_records_test", MODULE_PATH)
assert SPEC and SPEC.loader
records = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = records
SPEC.loader.exec_module(records)


def digest(value: bytes) -> str:
    encoded = base64.urlsafe_b64encode(hashlib.sha256(value).digest()).rstrip(b"=")
    return f"sha256={encoded.decode('ascii')}"


def layout(tmp_path: Path, row: tuple[str, str, str]) -> Path:
    site = tmp_path / "site-packages"
    dist_info = site / "example-1.0.dist-info"
    dist_info.mkdir(parents=True)
    record = dist_info / "RECORD"
    with record.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream, lineterminator="\n").writerows(
            [row, ("example-1.0.dist-info/RECORD", "", "")]
        )
    return site


def test_record_path_resolution_is_rooted_in_site_packages(tmp_path: Path) -> None:
    site = tmp_path / "site-packages"
    site.mkdir()
    assert (
        records.resolve_record_path(site, "package/module.py")
        == (site / "package" / "module.py").resolve()
    )
    with pytest.raises(ValueError):
        records.resolve_record_path(site, "../outside.py")


def test_valid_hash_size_and_empty_record_self_row_pass(tmp_path: Path) -> None:
    payload = b"locked payload\n"
    site = layout(tmp_path, ("package/module.py", digest(payload), str(len(payload))))
    target = site / "package" / "module.py"
    target.parent.mkdir()
    target.write_bytes(payload)
    result = records.verify_records(site)
    assert result["record_integrity"] is True
    assert result["distribution_count"] == result["record_file_count"] == 1
    assert result["record_rows_total"] == 2


def test_missing_record_target_fails(tmp_path: Path) -> None:
    site = layout(tmp_path, ("package/missing.py", digest(b"missing"), "7"))
    result = records.verify_records(site)
    assert result["record_integrity"] is False
    assert result["missing_record_targets"] == 1


def test_record_hash_mismatch_fails(tmp_path: Path) -> None:
    site = layout(tmp_path, ("package/module.py", digest(b"expected"), "6"))
    target = site / "package" / "module.py"
    target.parent.mkdir()
    target.write_bytes(b"actual")
    result = records.verify_records(site)
    assert result["record_integrity"] is False
    assert result["record_hash_mismatches"] == 1


def test_record_size_mismatch_fails(tmp_path: Path) -> None:
    payload = b"actual"
    site = layout(tmp_path, ("package/module.py", digest(payload), "999"))
    target = site / "package" / "module.py"
    target.parent.mkdir()
    target.write_bytes(payload)
    result = records.verify_records(site)
    assert result["record_integrity"] is False
    assert result["record_size_mismatches"] == 1


def test_invalid_hash_algorithm_is_a_parse_error(tmp_path: Path) -> None:
    payload = b"actual"
    site = layout(tmp_path, ("package/module.py", "not-a-hash=value", str(len(payload))))
    target = site / "package" / "module.py"
    target.parent.mkdir()
    target.write_bytes(payload)
    result = records.verify_records(site)
    assert result["record_integrity"] is False
    assert result["record_parse_errors"] == 1
