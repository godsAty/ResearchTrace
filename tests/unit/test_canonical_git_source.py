"""Git-blob canonical release source tests."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from scripts.canonical_git_source import (
    CanonicalSourceError,
    export_canonical_source,
    parse_ls_tree,
    read_blob,
    require_formal_release_state,
    validate_tree_path,
)


def git(repo: Path, *arguments: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *arguments],
        input=input_bytes,
        capture_output=True,
        check=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Canonical Test")
    git(root, "config", "user.email", "canonical@example.invalid")
    git(root, "config", "core.autocrlf", "false")
    return root


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").decode().strip()


def export(repo: Path, sha: str, tmp_path: Path, name: str = "out") -> tuple[Path, dict]:
    output = tmp_path / name
    manifest_path = tmp_path / f"{name}.json"
    manifest = export_canonical_source(repo, sha, output, manifest_path=manifest_path)
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest
    return output, manifest


def test_lf_blob_is_preserved_despite_crlf_worktree(repo: Path, tmp_path: Path) -> None:
    path = repo / "line endings.txt"
    path.write_bytes(b"alpha\nbeta\n")
    sha = commit(repo, "LF blob")
    path.write_bytes(b"alpha\r\nbeta\r\n")
    output, _ = export(repo, sha, tmp_path)
    assert path.read_bytes() != read_blob(
        repo, git(repo, "rev-parse", f"{sha}:line endings.txt").decode().strip()
    )
    assert (output / "line endings.txt").read_bytes() == b"alpha\nbeta\n"


def test_intentional_crlf_blob_is_preserved(repo: Path, tmp_path: Path) -> None:
    (repo / ".gitattributes").write_text("crlf.txt -text\n", encoding="ascii")
    (repo / "crlf.txt").write_bytes(b"alpha\r\nbeta\r\n")
    sha = commit(repo, "CRLF blob")
    output, _ = export(repo, sha, tmp_path)
    assert (output / "crlf.txt").read_bytes() == b"alpha\r\nbeta\r\n"


def test_binary_blob_is_byte_exact(repo: Path, tmp_path: Path) -> None:
    payload = bytes(range(256)) + b"\x00\r\n\xff\x10"
    (repo / "binary.bin").write_bytes(payload)
    sha = commit(repo, "binary blob")
    output, manifest = export(repo, sha, tmp_path)
    assert (output / "binary.bin").read_bytes() == payload
    row = next(item for item in manifest["files"] if item["path"] == "binary.bin")
    assert row["sha256"] == hashlib.sha256(payload).hexdigest()


def test_export_is_commit_addressed_not_worktree_addressed(repo: Path, tmp_path: Path) -> None:
    (repo / "value.txt").write_bytes(b"commit A\n")
    commit_a = commit(repo, "A")
    (repo / "value.txt").write_bytes(b"commit B\n")
    commit(repo, "B")
    output, manifest = export(repo, commit_a, tmp_path)
    assert (output / "value.txt").read_bytes() == b"commit A\n"
    assert manifest["source_commit"] == commit_a


def test_unicode_spaces_and_determinism(repo: Path, tmp_path: Path) -> None:
    (repo / "space name.txt").write_bytes(b"space")
    (repo / "研究.txt").write_bytes("字节\n".encode())
    sha = commit(repo, "special paths")
    manifests = []
    for index in range(3):
        output, manifest = export(repo, sha, tmp_path, f"out-{index}")
        assert (output / "研究.txt").read_bytes() == "字节\n".encode()
        manifests.append(manifest)
    assert manifests[0] == manifests[1] == manifests[2]


@pytest.mark.parametrize(
    "path", ["", "/absolute", "../escape", "a/../escape", ".git/config", r"a\b"]
)
def test_unsafe_paths_are_rejected(path: str) -> None:
    with pytest.raises(CanonicalSourceError):
        validate_tree_path(path)


@pytest.mark.parametrize(
    ("mode", "kind"),
    [("120000", "blob"), ("160000", "commit"), ("100600", "blob")],
)
def test_unsupported_modes_fail_closed(mode: str, kind: str) -> None:
    record = f"{mode} {kind} {'a' * 40}\tunsafe\x00".encode()
    with pytest.raises(CanonicalSourceError, match="unsupported"):
        parse_ls_tree(record)


def test_missing_blob_and_lfs_pointer_fail_closed(repo: Path, tmp_path: Path) -> None:
    with pytest.raises(CanonicalSourceError):
        read_blob(repo, "0" * 40)
    (repo / "asset.dat").write_bytes(
        b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64 + b"\nsize 1\n"
    )
    sha = commit(repo, "LFS pointer")
    with pytest.raises(CanonicalSourceError, match="LFS pointer"):
        export_canonical_source(repo, sha, tmp_path / "lfs-out")


def test_output_root_and_formal_policy_fail_closed(repo: Path, tmp_path: Path) -> None:
    (repo / "tracked.txt").write_bytes(b"tracked")
    sha = commit(repo, "tracked")
    with pytest.raises(CanonicalSourceError, match="outside"):
        export_canonical_source(repo, sha, repo / "inside")
    nonempty = tmp_path / "nonempty"
    nonempty.mkdir()
    (nonempty / "existing").write_text("x")
    with pytest.raises(CanonicalSourceError, match="empty"):
        export_canonical_source(repo, sha, nonempty)
    require_formal_release_state(repo, sha)
    (repo / "tracked.txt").write_bytes(b"dirty")
    with pytest.raises(CanonicalSourceError, match="clean"):
        require_formal_release_state(repo, sha)


def test_full_commit_sha_is_required(repo: Path, tmp_path: Path) -> None:
    (repo / "tracked.txt").write_bytes(b"tracked")
    sha = commit(repo, "tracked")
    with pytest.raises(CanonicalSourceError, match="40-character"):
        export_canonical_source(repo, sha[:12], tmp_path / "short")


@pytest.mark.skipif(os.name != "nt", reason="Windows checkout conversion regression")
def test_windows_autocrlf_checkout_differs_but_export_matches_blob(
    repo: Path, tmp_path: Path
) -> None:
    git(repo, "config", "core.autocrlf", "false")
    (repo / "windows.txt").write_bytes(b"one\ntwo\n")
    sha = commit(repo, "LF source")
    git(repo, "config", "core.autocrlf", "true")
    git(repo, "rm", "-q", "--cached", "windows.txt")
    git(repo, "reset", "-q", "--hard", sha)
    working = (repo / "windows.txt").read_bytes()
    output, _ = export(repo, sha, tmp_path)
    assert working == b"one\r\ntwo\r\n"
    assert (output / "windows.txt").read_bytes() == b"one\ntwo\n"
