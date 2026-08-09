"""Tests for filesystem snapshot and diff."""
import time
from pathlib import Path

import pytest

from researchtrace.capture.fs_collector import (
    create_snapshot,
    diff_snapshots,
    classify_artifact,
    _should_ignore,
    FileFingerprint,
    FileSnapshot,
    FileDiff,
    DEFAULT_IGNORE_PATTERNS,
)


class TestShouldIgnore:
    def test_git_ignored(self):
        assert _should_ignore(".git/config", [".git/**"]) is True

    def test_pycache_ignored(self):
        assert _should_ignore("__pycache__/module.pyc", ["__pycache__/**"]) is True

    def test_normal_file_not_ignored(self):
        assert _should_ignore("src/main.py", [".git/**", "__pycache__/**"]) is False

    def test_nested_ignored(self):
        assert _should_ignore("project/.venv/lib/python3.py", [".venv/**"]) is True

    def test_node_modules_ignored(self):
        assert _should_ignore("node_modules/package/index.js", ["node_modules/**"]) is True

    def test_researchtrace_ignored(self):
        assert _should_ignore(".researchtrace/objects/ab/cd", [".researchtrace/**"]) is True

    def test_no_patterns(self):
        assert _should_ignore("anything", []) is False

    def test_deep_nesting(self):
        assert _should_ignore("a/b/c/.git/config", [".git/**"]) is True


class TestCreateSnapshot:
    def test_snapshot_files(self, tmp_path):
        (tmp_path / "a.txt").write_text("hello")
        (tmp_path / "b.py").write_text("print('hi')")
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git" / "config").write_text("")

        snapshot = create_snapshot(tmp_path, ignore_patterns=[".git/**"])
        assert "a.txt" in snapshot.files
        assert "b.py" in snapshot.files
        assert ".git/config" not in snapshot.files

    def test_snapshot_ignores_dirs(self, tmp_path):
        (tmp_path / "subdir").mkdir()
        (tmp_path / "subdir" / "file.txt").write_text("content")
        snapshot = create_snapshot(tmp_path)
        assert "subdir/file.txt" in snapshot.files
        assert "subdir" not in snapshot.files

    def test_fingerprint_fields(self, tmp_path):
        (tmp_path / "data.csv").write_text("a,b\n1,2\n")
        snapshot = create_snapshot(tmp_path, ignore_patterns=[])
        fp = snapshot.files["data.csv"]
        assert fp.relative_path == "data.csv"
        assert fp.file_type == "file"
        assert fp.size > 0
        assert fp.mtime > 0

    def test_snapshot_default_ignores(self, tmp_path):
        (tmp_path / "__pycache__").mkdir()
        (tmp_path / "__pycache__" / "cache.pyc").write_bytes(b"\x00")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "main.py").write_text("x = 1")

        snapshot = create_snapshot(tmp_path)
        assert "src/main.py" in snapshot.files
        assert "__pycache__/cache.pyc" not in snapshot.files

    def test_empty_directory(self, tmp_path):
        snapshot = create_snapshot(tmp_path, ignore_patterns=[])
        assert len(snapshot.files) == 0

    def test_uses_default_patterns_when_none(self, tmp_path):
        (tmp_path / ".venv").mkdir()
        (tmp_path / ".venv" / "pkg.py").write_text("")
        (tmp_path / "app.py").write_text("")
        snapshot = create_snapshot(tmp_path)
        assert "app.py" in snapshot.files
        assert ".venv/pkg.py" not in snapshot.files


class TestDiffSnapshots:
    def test_created_files(self, tmp_path):
        (tmp_path / "a.txt").write_text("before")
        before = create_snapshot(tmp_path, ignore_patterns=[])
        (tmp_path / "a.txt").write_text("after")
        (tmp_path / "new.txt").write_text("new")
        after = create_snapshot(tmp_path, ignore_patterns=[])

        diff = diff_snapshots(before, after, tmp_path)
        assert "new.txt" in diff.created
        assert "a.txt" in diff.modified

    def test_deleted_files(self, tmp_path):
        (tmp_path / "a.txt").write_text("hello")
        (tmp_path / "b.txt").write_text("world")
        before = create_snapshot(tmp_path, ignore_patterns=[])
        (tmp_path / "b.txt").unlink()
        after = create_snapshot(tmp_path, ignore_patterns=[])

        diff = diff_snapshots(before, after, tmp_path)
        assert "b.txt" in diff.deleted

    def test_no_changes(self, tmp_path):
        (tmp_path / "a.txt").write_text("same")
        before = create_snapshot(tmp_path, ignore_patterns=[])
        after = create_snapshot(tmp_path, ignore_patterns=[])

        diff = diff_snapshots(before, after, tmp_path)
        assert len(diff.created) == 0
        assert len(diff.modified) == 0
        assert len(diff.deleted) == 0

    def test_multiple_changes(self, tmp_path):
        (tmp_path / "keep.txt").write_text("keep")
        (tmp_path / "modify.txt").write_text("old")
        (tmp_path / "delete.txt").write_text("bye")
        before = create_snapshot(tmp_path, ignore_patterns=[])

        (tmp_path / "modify.txt").write_text("new content here")
        (tmp_path / "delete.txt").unlink()
        (tmp_path / "add.txt").write_text("new")
        after = create_snapshot(tmp_path, ignore_patterns=[])

        diff = diff_snapshots(before, after, tmp_path)
        assert "add.txt" in diff.created
        assert "modify.txt" in diff.modified
        assert "delete.txt" in diff.deleted
        assert "keep.txt" not in diff.created
        assert "keep.txt" not in diff.modified
        assert "keep.txt" not in diff.deleted

    def test_empty_snapshots(self, tmp_path):
        before = FileSnapshot()
        after = FileSnapshot()
        diff = diff_snapshots(before, after, tmp_path)
        assert len(diff.created) == 0
        assert len(diff.modified) == 0
        assert len(diff.deleted) == 0


class TestClassifyArtifact:
    def test_image(self):
        assert classify_artifact("output/plot.png") == "image"
        assert classify_artifact("img.jpg") == "image"
        assert classify_artifact("photo.jpeg") == "image"
        assert classify_artifact("anim.gif") == "image"
        assert classify_artifact("icon.svg") == "image"

    def test_table(self):
        assert classify_artifact("data/results.csv") == "table"
        assert classify_artifact("data.parquet") == "table"
        assert classify_artifact("sheet.tsv") == "table"

    def test_json(self):
        assert classify_artifact("metrics.json") == "json"
        assert classify_artifact("lines.jsonl") == "json"

    def test_model(self):
        assert classify_artifact("model.pt") == "model"
        assert classify_artifact("model.safetensors") == "model"
        assert classify_artifact("model.onnx") == "model"
        assert classify_artifact("model.pkl") == "model"

    def test_log(self):
        assert classify_artifact("train.log") == "log"
        assert classify_artifact("output.txt") == "log"

    def test_report(self):
        assert classify_artifact("report.html") == "report"
        assert classify_artifact("summary.pdf") == "report"
        assert classify_artifact("notes.md") == "report"

    def test_patch(self):
        assert classify_artifact("fix.patch") == "patch"
        assert classify_artifact("changes.diff") == "patch"

    def test_other(self):
        assert classify_artifact("Makefile") == "other"
        assert classify_artifact("README.rst") == "other"


class TestFileFingerprint:
    def test_to_dict(self):
        fp = FileFingerprint(
            relative_path="src/main.py",
            file_type="file",
            size=1024,
            mtime=1000000.0,
        )
        d = fp.to_dict()
        assert d["relative_path"] == "src/main.py"
        assert d["file_type"] == "file"
        assert d["size"] == 1024
        assert d["mtime"] == 1000000.0
        assert d["checksum"] is None

    def test_to_dict_with_checksum(self):
        fp = FileFingerprint(
            relative_path="data.csv",
            file_type="file",
            size=512,
            mtime=2000000.0,
            checksum="abc123",
        )
        d = fp.to_dict()
        assert d["checksum"] == "abc123"


class TestDefaultIgnorePatterns:
    def test_contains_standard_patterns(self):
        assert ".git/**" in DEFAULT_IGNORE_PATTERNS
        assert ".researchtrace/**" in DEFAULT_IGNORE_PATTERNS
        assert "node_modules/**" in DEFAULT_IGNORE_PATTERNS
        assert "__pycache__/**" in DEFAULT_IGNORE_PATTERNS
        assert "dist/**" in DEFAULT_IGNORE_PATTERNS
        assert "build/**" in DEFAULT_IGNORE_PATTERNS
