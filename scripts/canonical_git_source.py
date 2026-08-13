"""Materialize release source bytes directly from commit-addressed Git blobs.

This module deliberately uses plumbing commands that return object database bytes.
It never asks Git to apply checkout, EOL, smudge, clean, or LFS transformations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

FULL_COMMIT = re.compile(r"[0-9a-fA-F]{40}")
SUPPORTED_MODES = {"100644", "100755"}
LFS_POINTER_PREFIX = b"version https://git-lfs.github.com/spec/v1\n"


class CanonicalSourceError(RuntimeError):
    """A canonical export invariant failed closed."""


@dataclass(frozen=True)
class GitBlobEntry:
    path: str
    git_mode: str
    git_blob_oid: str


def _git(repo: Path, arguments: Sequence[str], *, input_bytes: bytes | None = None) -> bytes:
    process = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        input=input_bytes,
        capture_output=True,
        check=False,
    )
    if process.returncode:
        detail = process.stderr.decode("utf-8", "replace").strip()
        raise CanonicalSourceError(f"git {' '.join(arguments)} failed: {detail}")
    return process.stdout


def resolve_commit(repo: Path, source_commit: str) -> str:
    if FULL_COMMIT.fullmatch(source_commit) is None:
        raise CanonicalSourceError("source_commit must be a full 40-character hexadecimal SHA")
    resolved = _git(repo, ["rev-parse", "--verify", f"{source_commit}^{{commit}}"])
    commit = resolved.decode("ascii", "strict").strip().lower()
    if commit != source_commit.lower():
        raise CanonicalSourceError("source_commit did not resolve to the exact requested commit")
    return commit


def validate_tree_path(path: str) -> PurePosixPath:
    if not path or "\x00" in path or "\\" in path:
        raise CanonicalSourceError(f"unsafe Git tree path: {path!r}")
    pure = PurePosixPath(path)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise CanonicalSourceError(f"unsafe Git tree path: {path!r}")
    if pure.parts[0].casefold() == ".git":
        raise CanonicalSourceError(f"Git metadata path is forbidden: {path!r}")
    return pure


def parse_ls_tree(data: bytes) -> list[GitBlobEntry]:
    entries: list[GitBlobEntry] = []
    for record in data.split(b"\x00"):
        if not record:
            continue
        try:
            header, raw_path = record.split(b"\t", 1)
            mode, object_type, raw_oid = header.split(b" ", 2)
            path = os.fsdecode(raw_path)
            mode_text = mode.decode("ascii", "strict")
            oid = raw_oid.decode("ascii", "strict")
        except (ValueError, UnicodeError) as exc:
            raise CanonicalSourceError("malformed NUL-delimited git ls-tree output") from exc
        validate_tree_path(path)
        if object_type != b"blob" or mode_text not in SUPPORTED_MODES:
            raise CanonicalSourceError(
                f"unsupported Git tree entry {path!r}: mode={mode_text}, "
                f"type={object_type.decode('ascii', 'replace')}"
            )
        if not re.fullmatch(r"[0-9a-f]{40,64}", oid):
            raise CanonicalSourceError(f"invalid blob object id for {path!r}")
        entries.append(GitBlobEntry(path, mode_text, oid))
    if len({entry.path.casefold() for entry in entries}) != len(entries):
        raise CanonicalSourceError("Git tree contains case-colliding output paths")
    return entries


def enumerate_tree(repo: Path, source_commit: str) -> tuple[str, list[GitBlobEntry]]:
    commit = resolve_commit(repo, source_commit)
    data = _git(repo, ["ls-tree", "-r", "-z", "--full-tree", commit])
    return commit, parse_ls_tree(data)


def read_blob(repo: Path, oid: str) -> bytes:
    return _git(repo, ["cat-file", "blob", oid])


def _safe_output_root(repo: Path, output_root: Path) -> Path:
    repo = repo.resolve()
    output = output_root.resolve()
    if output == repo or output.is_relative_to(repo):
        raise CanonicalSourceError("output root must be outside the source repository")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise CanonicalSourceError("output root must be absent or an empty directory")
    output.mkdir(parents=True, exist_ok=True)
    return output


def export_canonical_source(
    repo: Path,
    source_commit: str,
    output_root: Path,
    *,
    manifest_path: Path | None = None,
) -> dict[str, object]:
    repo = repo.resolve()
    output = _safe_output_root(repo, output_root)
    commit, entries = enumerate_tree(repo, source_commit)
    rows: list[dict[str, object]] = []
    expected_paths: set[str] = set()
    for entry in entries:
        relative = validate_tree_path(entry.path)
        blob = read_blob(repo, entry.git_blob_oid)
        if blob.startswith(LFS_POINTER_PREFIX):
            raise CanonicalSourceError(f"Git LFS pointer is not release payload: {entry.path!r}")
        destination = output.joinpath(*relative.parts)
        resolved_parent = destination.parent.resolve()
        if resolved_parent != output and not resolved_parent.is_relative_to(output):
            raise CanonicalSourceError(f"destination escapes output root: {entry.path!r}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(blob)
        if entry.git_mode == "100755" and os.name != "nt":
            destination.chmod(destination.stat().st_mode | 0o111)
        digest = hashlib.sha256(blob).hexdigest()
        rows.append(
            {
                "path": entry.path,
                "git_mode": entry.git_mode,
                "git_blob_oid": entry.git_blob_oid,
                "size": len(blob),
                "sha256": digest,
            }
        )
        expected_paths.add(entry.path)

    actual_paths = {
        path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()
    }
    missing = sorted(expected_paths - actual_paths)
    extra = sorted(actual_paths - expected_paths)
    size_mismatches: list[str] = []
    sha_mismatches: list[str] = []
    for row in rows:
        target = output.joinpath(*PurePosixPath(str(row["path"])).parts)
        if not target.is_file():
            continue
        payload = target.read_bytes()
        if len(payload) != row["size"]:
            size_mismatches.append(str(row["path"]))
        if hashlib.sha256(payload).hexdigest() != row["sha256"]:
            sha_mismatches.append(str(row["path"]))
    verified = not any((missing, extra, size_mismatches, sha_mismatches))
    manifest: dict[str, object] = {
        "schema_version": 1,
        "source_commit": commit,
        "tracked_file_count": len(rows),
        "files": rows,
        "verification": {
            "missing_files": missing,
            "extra_files": extra,
            "size_mismatches": size_mismatches,
            "sha256_mismatches": sha_mismatches,
            "canonical_source_export_verified": verified,
        },
    }
    if not verified:
        raise CanonicalSourceError("canonical source post-materialization verification failed")
    if manifest_path is not None:
        manifest_path = manifest_path.resolve()
        if manifest_path == output or manifest_path.is_relative_to(output):
            raise CanonicalSourceError("manifest must be outside the canonical source tree")
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return manifest


def require_formal_release_state(repo: Path, source_commit: str) -> str:
    commit = resolve_commit(repo, source_commit)
    head = _git(repo, ["rev-parse", "HEAD"]).decode("ascii", "strict").strip().lower()
    if head != commit:
        raise CanonicalSourceError("formal release source_commit must equal HEAD")
    if _git(repo, ["status", "--porcelain=v1", "--untracked-files=no"]):
        raise CanonicalSourceError("formal release requires a clean tracked working tree")
    return commit


def verify_wheel_source_member(
    repo: Path, source_commit: str, source_path: str, wheel_bytes: bytes
) -> dict[str, object]:
    commit, entries = enumerate_tree(repo, source_commit)
    match = next((entry for entry in entries if entry.path == source_path), None)
    if match is None:
        raise CanonicalSourceError(f"tracked source path is absent at {commit}: {source_path}")
    blob = read_blob(repo, match.git_blob_oid)
    return {
        "source_commit": commit,
        "source_path": source_path,
        "git_blob_oid": match.git_blob_oid,
        "git_blob_sha256": hashlib.sha256(blob).hexdigest(),
        "artifact_member_sha256": hashlib.sha256(wheel_bytes).hexdigest(),
        "raw_bytes_match": blob == wheel_bytes,
    }


def verify_wheel_python_sources(repo: Path, source_commit: str, wheel: Path) -> dict[str, object]:
    """Compare tracked Python package source blobs with raw Wheel member bytes."""
    commit, entries = enumerate_tree(repo, source_commit)
    candidates = [
        entry
        for entry in entries
        if entry.path.startswith("src/researchtrace/")
        and entry.path.endswith((".py", ".pyi", ".typed"))
    ]
    missing: list[str] = []
    mismatches: list[str] = []
    matches = 0
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        for entry in candidates:
            member = entry.path.removeprefix("src/")
            if member not in names:
                missing.append(member)
                continue
            if read_blob(repo, entry.git_blob_oid) != archive.read(member):
                mismatches.append(member)
            else:
                matches += 1
    return {
        "source_commit": commit,
        "authoritative_source": "git_blob_bytes",
        "tracked_python_source_count": len(candidates),
        "matching_members": matches,
        "missing_members": missing,
        "sha256_mismatches": mismatches,
        "normalized_text_fallback_present": False,
        "passed": not missing and not mismatches,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--require-formal-state",
        action="store_true",
        help="Require source_commit == HEAD and a clean tracked working tree.",
    )
    arguments = parser.parse_args(argv)
    try:
        if arguments.require_formal_state:
            require_formal_release_state(arguments.repo, arguments.source_commit)
        manifest = export_canonical_source(
            arguments.repo,
            arguments.source_commit,
            arguments.output_root,
            manifest_path=arguments.manifest,
        )
    except (CanonicalSourceError, OSError) as exc:
        parser.exit(2, f"canonical source export failed: {exc}\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
