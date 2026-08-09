"""Locked Wheel member provenance and byte-immutability accounting."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "assemble_locked_runtime.py"
SPEC = importlib.util.spec_from_file_location("runtime_provenance_test", MODULE_PATH)
assert SPEC and SPEC.loader
provenance_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = provenance_module
SPEC.loader.exec_module(provenance_module)


def provenance_for(site: Path) -> dict[str, object]:
    values = {
        "package/native.pyd": b"binary C:\\Users\\upstream\\build\\native.pdb",
        "package/module.py": b"SOURCE = '/home/upstream/project'\n",
        "example-1.0.dist-info/METADATA": b"Name: example\nVersion: 1.0\n",
        "package/README.txt": b"example /home/documentation/path\n",
    }
    rows = []
    for relative, payload in values.items():
        target = site.joinpath(*relative.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        original_hash = hashlib.sha256(payload).hexdigest()
        rows.append(
            {
                "package": "example",
                "version": "1.0",
                "wheel_filename": "example-1.0-cp313-win_amd64.whl",
                "wheel_sha256": "a" * 64,
                "expected_wheel_sha256": "a" * 64,
                "wheel_member_path": relative,
                "runtime_target_path": relative,
                "original_member_sha256": original_hash,
                "runtime_file_sha256": original_hash,
                "byte_identical": True,
                "path_relocated": False,
                "generated_metadata": False,
                "is_researchtrace": False,
            }
        )
    return {
        "schema_version": 1,
        "locked_wheel_count": 1,
        "third_party_wheel_count": 1,
        "researchtrace_wheel_count": 0,
        "files": rows,
    }


def test_all_third_party_payload_types_are_initially_byte_identical(tmp_path: Path) -> None:
    site = tmp_path / "site-packages"
    value = provenance_for(site)
    result = provenance_module.audit_existing_payload(value, site)
    assert result["third_party_payload_files"] == 4
    assert result["third_party_payload_byte_identical"] == 4
    assert result["third_party_payload_modified"] == 0
    assert result["payload_immutability"] is True


@pytest.mark.parametrize(
    ("relative", "counter"),
    [
        ("package/native.pyd", "third_party_binary_modified"),
        ("package/module.py", "third_party_source_modified"),
        ("example-1.0.dist-info/METADATA", "third_party_metadata_modified"),
    ],
)
def test_binary_source_and_metadata_changes_are_detected(
    tmp_path: Path, relative: str, counter: str
) -> None:
    site = tmp_path / "site-packages"
    value = provenance_for(site)
    site.joinpath(*relative.split("/")).write_bytes(b"modified")
    result = provenance_module.audit_existing_payload(value, site)
    assert result["third_party_payload_modified"] == 1
    assert result[counter] == 1
    assert result["payload_immutability"] is False


@pytest.mark.parametrize("value", ["../escape", "/absolute", r"package\module.py"])
def test_unsafe_wheel_member_paths_are_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        provenance_module.safe_member_path(value)
