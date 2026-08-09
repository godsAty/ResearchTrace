"""Tests for StorageService."""
import pytest
from pathlib import Path
from researchtrace.storage.database import init_database, ProjectDatabase, get_session
from researchtrace.storage.repositories import ProjectRepository
from researchtrace.services.storage_service import StorageService


class TestStorageService:
    @pytest.fixture
    def project_dir(self, tmp_path):
        """Create a real initialized project directory."""
        rt = tmp_path / ".researchtrace"
        rt.mkdir()
        (rt / "objects").mkdir()
        db_path = rt / "researchtrace.db"
        init_database(db_path)
        # Create project row
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                repo = ProjectRepository(session)
                repo.get_or_create("test-project", str(tmp_path))
        return tmp_path

    def test_stats_returns_expected_keys(self, project_dir):
        """stats() should return a dict with expected keys."""
        service = StorageService(project_dir)
        stats = service.stats()
        assert "db_size_bytes" in stats
        assert "object_count" in stats
        assert "referenced_objects" in stats
        assert "unreferenced_objects" in stats
        assert "missing_objects" in stats
        assert "orphan_database_records" in stats
        assert "reclaimable_size" in stats
        assert "running_run_count" in stats
        assert stats["db_size_bytes"] > 0

    def test_plan_gc_finds_no_unreferenced(self, project_dir):
        """GC plan should find no unreferenced objects in fresh project."""
        service = StorageService(project_dir)
        result = service.plan_gc()
        assert len(result["candidate_objects"]) == 0

    def test_gc_dry_run_default(self, project_dir):
        """execute_gc default should be dry_run."""
        service = StorageService(project_dir)
        result = service.execute_gc()
        assert "candidate_objects" in result

    def test_gc_no_confirm_returns_error(self, project_dir):
        """execute_gc with confirm=False should return error."""
        service = StorageService(project_dir)
        result = service.execute_gc(confirm=False, dry_run=False)
        assert result["status"] == "error"
        assert result["error"] == "confirmation_required"

    def test_vacuum_no_confirm_returns_error(self, project_dir):
        """vacuum with confirm=False should return error."""
        service = StorageService(project_dir)
        result = service.vacuum(confirm=False)
        assert result["status"] == "error"
        assert result["error"] == "confirmation_required"

    def test_vacuum_with_confirm(self, project_dir):
        """vacuum with confirm=True should succeed."""
        service = StorageService(project_dir)
        result = service.vacuum(confirm=True)
        assert result["status"] == "vacuumed"

    def test_find_orphans_returns_structure(self, project_dir):
        """find_orphans should return proper structure."""
        service = StorageService(project_dir)
        result = service.find_orphans()
        assert "unreferenced_objects" in result
        assert "missing_objects" in result
        assert "orphan_artifact_records" in result
        assert "orphan_run_object_references" in result
        assert "orphan_export_references" in result
        assert "orphan_log_references" in result
        assert "stale_temporary_objects" in result
        assert "summary" in result
