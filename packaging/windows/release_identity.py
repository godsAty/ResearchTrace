"""Produce and validate the fail-closed ResearchTrace release identity manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 1
PROJECT_NAME = "researchtrace"
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
REQUIRED_FIELDS = {
    "schema_version",
    "source_commit",
    "project_name",
    "project_version",
    "wheel_filename",
    "wheel_size",
    "wheel_sha256",
}


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def wheel_metadata(path: Path) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(path) as archive:
            names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
            if len(names) != 1:
                raise ValueError("Wheel must contain exactly one .dist-info/METADATA")
            metadata = archive.read(names[0]).decode("utf-8", errors="strict")
    except (OSError, zipfile.BadZipFile, KeyError, UnicodeError) as exc:
        raise ValueError(f"invalid Wheel archive: {path}") from exc
    name = re.search(r"(?m)^Name:\s*(.+?)\s*$", metadata)
    version = re.search(r"(?m)^Version:\s*(.+?)\s*$", metadata)
    if not name or not version:
        raise ValueError("Wheel METADATA lacks Name or Version")
    return canonical_name(name.group(1)), version.group(1)


def project_identity(pyproject: Path) -> tuple[str, str]:
    try:
        text = pyproject.read_text(encoding="utf-8")
        section = re.search(r"(?ms)^\[project\]\s*$\n(.*?)(?=^\[|\Z)", text)
        if not section:
            raise ValueError("missing [project] section")
        name = re.search(r'(?m)^name\s*=\s*["\']([^"\']+)["\']\s*$', section.group(1))
        version = re.search(r'(?m)^version\s*=\s*["\']([^"\']+)["\']\s*$', section.group(1))
        if not name or not version:
            raise ValueError("missing static project name or version")
        return canonical_name(name.group(1)), version.group(1)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"invalid project metadata: {pyproject}") from exc


def validate_source_commit(value: object) -> str:
    commit = str(value).lower()
    if not COMMIT_RE.fullmatch(commit):
        raise ValueError("source_commit must be a full 40-character Git SHA")
    return commit


def create_identity(wheel: Path, pyproject: Path, source_commit: str) -> dict[str, object]:
    if not wheel.is_file():
        raise FileNotFoundError(f"Wheel is missing: {wheel}")
    commit = validate_source_commit(source_commit)
    project_name, project_version = project_identity(pyproject)
    wheel_name, wheel_version = wheel_metadata(wheel)
    if wheel_name != project_name or wheel_version != project_version:
        raise ValueError("Wheel METADATA does not match pyproject project identity")
    return {
        "schema_version": SCHEMA_VERSION,
        "source_commit": commit,
        "project_name": project_name,
        "project_version": project_version,
        "wheel_filename": wheel.name,
        "wheel_size": wheel.stat().st_size,
        "wheel_sha256": sha256_file(wheel),
    }


def load_identity(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"release identity is missing: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"malformed release identity: {path}") from exc
    if not isinstance(value, dict) or set(value) != REQUIRED_FIELDS:
        raise ValueError("release identity fields do not match schema")
    if value["schema_version"] != SCHEMA_VERSION:
        raise ValueError("unsupported release identity schema_version")
    validate_source_commit(value["source_commit"])
    if canonical_name(str(value["project_name"])) != PROJECT_NAME:
        raise ValueError("release identity project_name mismatch")
    if not isinstance(value["wheel_size"], int) or value["wheel_size"] < 1:
        raise ValueError("release identity wheel_size is invalid")
    if not SHA256_RE.fullmatch(str(value["wheel_sha256"])):
        raise ValueError("release identity wheel_sha256 is invalid")
    filename = str(value["wheel_filename"])
    if PurePosixPath(filename).name != filename or not filename.endswith(".whl"):
        raise ValueError("release identity wheel_filename is unsafe")
    return value


def validate_identity(
    identity_path: Path,
    wheel: Path,
    pyproject: Path,
    *,
    expected_source_commit: str,
) -> dict[str, object]:
    identity = load_identity(identity_path)
    if identity["source_commit"] != validate_source_commit(expected_source_commit):
        raise ValueError("release identity source_commit mismatch")
    project_name, project_version = project_identity(pyproject)
    if identity["project_name"] != project_name or identity["project_version"] != project_version:
        raise ValueError("release identity project metadata mismatch")
    if not wheel.is_file():
        raise FileNotFoundError(f"Wheel is missing: {wheel}")
    wheel_name, wheel_version = wheel_metadata(wheel)
    checks = {
        "filename": wheel.name == identity["wheel_filename"],
        "size": wheel.stat().st_size == identity["wheel_size"],
        "sha256": sha256_file(wheel) == identity["wheel_sha256"],
        "name": wheel_name == identity["project_name"],
        "version": wheel_version == identity["project_version"],
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"release identity Wheel mismatch: {', '.join(failed)}")
    return identity


def validate_evidence_root(
    path: Path, project_root: Path, *, allow_historical_readonly: bool = False
) -> Path:
    resolved = path.resolve()
    project = project_root.resolve()
    protected = project / ".test-results" / "freeze"
    if (resolved == protected or protected in resolved.parents) and not allow_historical_readonly:
        raise ValueError("historical freeze is a protected read-only evidence root")
    if resolved == project or project / ".git" == resolved or project / ".git" in resolved.parents:
        raise ValueError("evidence root cannot be the project root or Git metadata")
    tracked_roots = (project / "packaging", project / "src", project / "tests", project / "scripts")
    if any(resolved == root or root in resolved.parents for root in tracked_roots):
        raise ValueError("evidence root cannot be inside tracked source")
    return resolved


def write_identity(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--pyproject", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--identity", type=Path)
    args = parser.parse_args(argv)
    if bool(args.output) == bool(args.identity):
        parser.error("exactly one of --output or --identity is required")
    if args.output:
        value = create_identity(args.wheel, args.pyproject, args.source_commit)
        write_identity(args.output, value)
    else:
        value = validate_identity(
            args.identity, args.wheel, args.pyproject, expected_source_commit=args.source_commit
        )
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
