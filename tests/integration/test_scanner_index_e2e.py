"""Integration tests for scanner index in the file capture flow."""
import json
import os
import time

from researchtrace.capture.fs_collector import create_snapshot, diff_snapshots
from researchtrace.capture.scanner_index import ScannerIndex


class TestScannerIndexE2E:
    def test_index_persists_after_save(self, tmp_path):
        """Saved index should reload correctly."""
        index_path = tmp_path / ".researchtrace" / "scanner-index.json"
        index_path.parent.mkdir(parents=True)
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("src/main.py", 1000, 1700000000000000000, "dev:ino:123", "abc123")
        idx.save()
        assert index_path.exists()
        idx2 = ScannerIndex(index_path, project_root=tmp_path)
        entry = idx2.get_entry("src/main.py")
        assert entry is not None
        assert entry.size == 1000
        assert entry.fingerprint == "abc123"

    def test_project_root_saved(self, tmp_path):
        """project_root should be saved and non-null."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 1700000000000000000, "id1")
        idx.save()

        with open(index_path) as f:
            data = json.load(f)
        assert data["project_root"] is not None
        assert data["project_root"] != "null"

    def test_schema_version_saved(self, tmp_path):
        """schema_version should be saved."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.save()

        with open(index_path) as f:
            data = json.load(f)
        assert data["schema_version"] == 2
        assert len(data["project_identifier"]) == 64
        assert data["identity_policy"]["fallback"] == "path_metadata_fingerprint"
        assert isinstance(data["warnings"], list)

    def test_no_change_detection(self, tmp_path):
        """Same file should be detected as unchanged."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 1700000000000000000, "id1")
        changes = idx.detect_changes({"file.txt": (100, 1700000000000000000, "id1")})
        unchanged = [c for c in changes if c.change_type == "unchanged"]
        assert len(unchanged) == 1

    def test_modified_detection(self, tmp_path):
        """Modified file should be detected."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 1700000000000000000, "id1")
        changes = idx.detect_changes({"file.txt": (200, 1700000001000000000, "id1")})
        modified = [c for c in changes if c.change_type == "modified"]
        assert len(modified) == 1

    def test_created_detection(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        changes = idx.detect_changes({"new.py": (500, 1700000000000000000, "id2")})
        created = [c for c in changes if c.change_type == "created"]
        assert len(created) == 1

    def test_deleted_detection(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("old.py", 300, 1700000000000000000, "id3")
        changes = idx.detect_changes({})
        deleted = [c for c in changes if c.change_type == "deleted"]
        assert len(deleted) == 1

    def test_remove_entry(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("temp.txt", 50, 1700000000000000000, "id4")
        assert idx.entry_count == 1
        removed = idx.remove_entry("temp.txt")
        assert removed is True
        assert idx.entry_count == 0

    def test_corrupted_index_rebuilds(self, tmp_path):
        """Corrupted JSON should not crash; index starts empty."""
        index_path = tmp_path / "index.json"
        index_path.write_text("not valid json{{{")
        idx = ScannerIndex(index_path, project_root=tmp_path)
        assert idx.entry_count == 0
        assert idx.warnings

    def test_same_size_and_mtime_content_change_is_detected(self, tmp_path):
        path = tmp_path / "payload.txt"
        path.write_text("aaaa")
        before = create_snapshot(tmp_path)
        original = path.stat()

        path.write_text("bbbb")
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
        after = create_snapshot(tmp_path)

        diff = diff_snapshots(before, after, tmp_path)
        assert diff.modified == ["payload.txt"]
        assert before.files["payload.txt"].checksum != after.files["payload.txt"].checksum

    def test_path_replacement_with_new_file_identity_is_detected(self, tmp_path):
        path = tmp_path / "payload.txt"
        replacement = tmp_path / "replacement.tmp"
        path.write_text("same")
        before = create_snapshot(tmp_path)
        original = path.stat()

        time.sleep(0.01)
        replacement.write_text("same")
        os.utime(replacement, ns=(original.st_atime_ns, original.st_mtime_ns))
        os.replace(replacement, path)
        after = create_snapshot(tmp_path)

        diff = diff_snapshots(before, after, tmp_path)
        assert diff.modified == ["payload.txt"]
        assert (
            before.files["payload.txt"].file_identity
            != after.files["payload.txt"].file_identity
        )

    def test_custom_ignore_rules_cannot_reinclude_internal_state(self, tmp_path):
        internal = tmp_path / ".researchtrace" / "tmp" / "logs"
        internal.mkdir(parents=True)
        (internal / "active.log").write_text("secret")
        (tmp_path / "visible.txt").write_text("visible")

        snapshot = create_snapshot(tmp_path, ignore_patterns=["custom/**"])

        assert "visible.txt" in snapshot.files
        assert not any(path.startswith(".researchtrace/") for path in snapshot.files)

    def test_atomic_save(self, tmp_path):
        """Temp file should not remain after save."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("a.txt", 100, 1700000000000000000, "id1")
        idx.save()
        tmp_path_file = index_path.with_suffix(".tmp")
        assert not tmp_path_file.exists()
        assert index_path.exists()

    def test_schema_mismatch_rebuilds(self, tmp_path):
        """Incompatible schema should rebuild."""
        index_path = tmp_path / "index.json"
        # Write incompatible schema
        index_path.write_text(json.dumps({
            "schema_version": 999,
            "project_root": str(tmp_path),
            "entries": [],
        }))
        idx = ScannerIndex(index_path, project_root=tmp_path)
        assert idx.entry_count == 0

    def test_project_root_mismatch_rebuilds(self, tmp_path):
        """Different project root should rebuild."""
        index_path = tmp_path / "index.json"
        # Write with different project root
        index_path.write_text(json.dumps({
            "schema_version": 1,
            "project_root": "/different/path",
            "entries": [{"relative_path": "a.txt", "size": 100, "mtime_ns": 0, "file_identity": "x"}],
        }))
        idx = ScannerIndex(index_path, project_root=tmp_path)
        assert idx.entry_count == 0
