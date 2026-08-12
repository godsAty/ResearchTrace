"""Fail-closed contracts for the dynamic release identity."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "release_identity.py"
SPEC = importlib.util.spec_from_file_location("release_identity_test", MODULE_PATH)
assert SPEC and SPEC.loader
identity = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = identity
SPEC.loader.exec_module(identity)

COMMIT = "a" * 40


def write_project(root: Path, version: str = "1.2.3") -> Path:
    path = root / "pyproject.toml"
    path.write_text(f'[project]\nname = "researchtrace"\nversion = "{version}"\n', encoding="utf-8")
    return path


def write_wheel(root: Path, *, version: str = "1.2.3", filename: str | None = None) -> Path:
    path = root / (filename or f"researchtrace-{version}-py3-none-any.whl")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            f"researchtrace-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.1\nName: ResearchTrace\nVersion: {version}\n",
        )
    return path


def manifest(root: Path) -> tuple[Path, Path, Path]:
    wheel = write_wheel(root)
    project = write_project(root)
    path = root / "release-identity.json"
    identity.write_identity(path, identity.create_identity(wheel, project, COMMIT))
    return path, wheel, project


def validate(path: Path, wheel: Path, project: Path, commit: str = COMMIT):
    return identity.validate_identity(path, wheel, project, expected_source_commit=commit)


def test_valid_identity_is_accepted(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    assert (
        validate(path, wheel, project)["wheel_sha256"]
        == hashlib.sha256(wheel.read_bytes()).hexdigest()
    )


def test_missing_identity_is_rejected(tmp_path: Path) -> None:
    wheel = write_wheel(tmp_path)
    with pytest.raises(FileNotFoundError, match="identity is missing"):
        validate(tmp_path / "missing.json", wheel, write_project(tmp_path))


def test_malformed_identity_is_rejected(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        validate(path, wheel, project)


def test_missing_wheel_is_rejected(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    wheel.unlink()
    with pytest.raises(FileNotFoundError, match="Wheel is missing"):
        validate(path, wheel, project)


@pytest.mark.parametrize("field", ["wheel_filename", "wheel_size", "wheel_sha256"])
def test_wheel_identity_tampering_is_rejected(tmp_path: Path, field: str) -> None:
    path, wheel, project = manifest(tmp_path)
    value = json.loads(path.read_text(encoding="utf-8"))
    value[field] = {"wheel_filename": "other.whl", "wheel_size": 1, "wheel_sha256": "0" * 64}[field]
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="Wheel mismatch"):
        validate(path, wheel, project)


def test_wheel_version_mismatch_is_rejected(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    replacement = write_wheel(tmp_path, version="9.9.9", filename=wheel.name)
    value = json.loads(path.read_text(encoding="utf-8"))
    value["wheel_size"] = replacement.stat().st_size
    value["wheel_sha256"] = hashlib.sha256(replacement.read_bytes()).hexdigest()
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        validate(path, replacement, project)


def test_source_commit_mismatch_is_rejected(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    with pytest.raises(ValueError, match="source_commit mismatch"):
        validate(path, wheel, project, "b" * 40)


def test_cross_stage_wheel_byte_tampering_fails_closed(tmp_path: Path) -> None:
    path, wheel, project = manifest(tmp_path)
    wheel.write_bytes(wheel.read_bytes() + b"tampered-at-next-stage")
    with pytest.raises(ValueError, match="Wheel mismatch"):
        validate(path, wheel, project)


def test_evidence_roots_are_explicit_isolated_and_protected(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    first = identity.validate_evidence_root(tmp_path / "evidence-a", project)
    second = identity.validate_evidence_root(tmp_path / "evidence-b", project)
    assert first != second
    with pytest.raises(ValueError, match="historical freeze"):
        identity.validate_evidence_root(project / ".test-results" / "freeze", project)
    assert (
        identity.validate_evidence_root(
            project / ".test-results" / "freeze",
            project,
            allow_historical_readonly=True,
        )
        == (project / ".test-results" / "freeze").resolve()
    )
    with pytest.raises(ValueError, match="tracked source"):
        identity.validate_evidence_root(project / "packaging" / "generated", project)
    with pytest.raises(ValueError, match="Git metadata"):
        identity.validate_evidence_root(project / ".git" / "evidence", project)
