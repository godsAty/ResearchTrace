"""Tests for the persistent file index."""

from pathlib import Path

from researchtrace.capture.scanner_index import ScannerIndex


class TestScannerIndex:
    def test_create_and_load(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 12345, "id1")
        idx.save()

        # Verify new format
        import json
        raw = json.loads(index_path.read_text())
        assert raw["schema_version"] == 2
        assert raw["project_root"] == str(tmp_path)
        assert "entries" in raw

        idx2 = ScannerIndex(index_path, project_root=tmp_path)
        entry = idx2.get_entry("file.txt")
        assert entry is not None
        assert entry.size == 100

    def test_mismatched_project_root_clears(self, tmp_path):
        """Index from different project should be cleared."""
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=Path("/other/project"))
        idx.update_entry("file.txt", 100, 12345, "id1")
        idx.save()

        # Load with different project root
        idx2 = ScannerIndex(index_path, project_root=tmp_path)
        assert idx2.entry_count == 0

    def test_detect_created(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        changes = idx.detect_changes({"new.txt": (50, 1000, "id1")})
        assert len(changes) == 1
        assert changes[0].change_type == "created"

    def test_detect_modified(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 12345, "id1")
        changes = idx.detect_changes({"file.txt": (200, 12346, "id1")})
        assert len(changes) == 1
        assert changes[0].change_type == "modified"

    def test_detect_deleted(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("old.txt", 100, 12345, "id1")
        changes = idx.detect_changes({})
        assert len(changes) == 1
        assert changes[0].change_type == "deleted"

    def test_no_changes(self, tmp_path):
        index_path = tmp_path / "index.json"
        idx = ScannerIndex(index_path, project_root=tmp_path)
        idx.update_entry("file.txt", 100, 12345, "id1")
        changes = idx.detect_changes({"file.txt": (100, 12345, "id1")})
        assert len(changes) == 1
        assert changes[0].change_type == "unchanged"
