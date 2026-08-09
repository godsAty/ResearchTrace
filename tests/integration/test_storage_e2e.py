"""E2E tests for Storage service with real project, database, and object store."""
import hashlib
import sys
import os
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.services.storage_service import StorageService
from researchtrace.storage.database import ProjectDatabase, get_session, init_database
from researchtrace.storage.repositories import ArtifactRepository, ProjectRepository
from researchtrace.storage.object_store import ObjectStore


@pytest.fixture
def project(tmp_path):
    """Create a real initialized project."""
    svc = ProjectService()
    return svc.init_project(root=tmp_path, name="storage-test")


@pytest.fixture
def service(project):
    """Create StorageService for project."""
    return StorageService(project)


class TestStorageStats:
    """Storage statistics tests."""

    def test_empty_project_stats(self, service):
        """Case 1: Empty project should have valid stats."""
        stats = service.stats()

        assert stats["schema_version"] == 1
        assert stats["object_count"] == 0
        assert stats["total_size"] == 0
        assert stats["referenced_objects"] == 0
        assert stats["unreferenced_objects"] == 0
        assert stats["missing_objects"] == 0
        assert stats["orphan_database_records"] == 0
        assert stats["reclaimable_size"] == 0
        assert stats["running_run_count"] == 0
        assert stats["project_name"] == "storage-test"

    def test_referenced_object_counted(self, service, project):
        """Case 2: Objects referenced by artifacts should be counted."""
        # Create a test file and store it
        store = ObjectStore(project / ".researchtrace" / "objects")
        test_data = b"test content for storage"
        checksum = store.store_bytes(test_data)

        # Create a run and artifact referencing it
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                proj_repo = ProjectRepository(session)
                proj = proj_repo.get()
                from researchtrace.domain.models import Artifact, RunArtifact, generate_id
                art = Artifact(
                    id=generate_id(),
                    checksum=checksum,
                    original_relative_path="test.bin",
                    size_bytes=len(test_data),
                    artifact_kind="other",
                )
                session.add(art)
                session.flush()

        stats = service.stats()
        assert stats["referenced_objects"] >= 1

    def test_unreferenced_objects_counted(self, service, project):
        """Case 3: Objects not referenced should be counted as unreferenced."""
        store = ObjectStore(project / ".researchtrace" / "objects")
        store.store_bytes(b"unreferenced data")

        stats = service.stats()
        assert stats["unreferenced_objects"] >= 1
        assert stats["reclaimable_size"] > 0

    def test_missing_objects_counted(self, service, project):
        """Case 4: DB references without actual objects should be counted as missing."""
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Artifact, generate_id
                fake_checksum = hashlib.sha256(b"does not exist").hexdigest()
                art = Artifact(
                    id=generate_id(),
                    checksum=fake_checksum,
                    original_relative_path="missing.bin",
                    size_bytes=100,
                )
                session.add(art)
                session.flush()

        stats = service.stats()
        assert stats["missing_objects"] >= 1


class TestStorageGC:
    """Garbage collection tests."""

    def test_gc_plan_no_modify(self, service, project):
        """Case 5: GC Plan should not modify any files."""
        store = ObjectStore(project / ".researchtrace" / "objects")
        store.store_bytes(b"to be planned")

        objects_before = list((project / ".researchtrace" / "objects").rglob("*"))
        files_before = [f for f in objects_before if f.is_file()]

        plan = service.plan_gc()

        objects_after = list((project / ".researchtrace" / "objects").rglob("*"))
        files_after = [f for f in objects_after if f.is_file()]

        assert len(files_before) == len(files_after)
        assert len(plan["candidate_objects"]) >= 1

    def test_gc_no_confirm_rejected(self, service):
        """Case 6: GC without confirm should be rejected."""
        result = service.execute_gc(confirm=False, dry_run=False)
        assert result["status"] == "error"
        assert result["error"] == "confirmation_required"

    def test_gc_execute_removes_only_unreferenced(self, service, project):
        """Case 7: GC should only remove unreferenced objects."""
        store = ObjectStore(project / ".researchtrace" / "objects")

        # Create referenced object
        ref_data = b"referenced data"
        ref_checksum = store.store_bytes(ref_data)

        # Create unreferenced object
        unref_data = b"unreferenced data"
        unref_checksum = store.store_bytes(unref_data)

        # Create artifact referencing ref_checksum
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Artifact, generate_id
                art = Artifact(
                    id=generate_id(),
                    checksum=ref_checksum,
                    original_relative_path="referenced.bin",
                    size_bytes=len(ref_data),
                )
                session.add(art)
                session.flush()

        # Execute GC
        result = service.execute_gc(confirm=True, dry_run=False)
        assert result["status"] == "completed"

        # Referenced object should still exist
        assert store.exists(ref_checksum)

        # Unreferenced object should be removed
        assert not store.exists(unref_checksum)

    def test_gc_plan_then_add_reference(self, service, project):
        """Case 8: Adding reference after plan should protect object during execute."""
        store = ObjectStore(project / ".researchtrace" / "objects")
        test_data = b"protect me"
        checksum = store.store_bytes(test_data)

        # Plan says it's a candidate
        plan = service.plan_gc()
        candidate_ids = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_ids

        # Now add a reference
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Artifact, generate_id
                art = Artifact(
                    id=generate_id(),
                    checksum=checksum,
                    original_relative_path="protected.bin",
                    size_bytes=len(test_data),
                )
                session.add(art)
                session.flush()

        # Execute - should re-verify and skip this object
        result = service.execute_gc(confirm=True, dry_run=False)
        assert store.exists(checksum)  # Object should still exist


class TestStorageVacuum:
    """Vacuum tests."""

    def test_vacuum_no_confirm_rejected(self, service):
        """Case 9: Vacuum without confirm should be rejected."""
        result = service.vacuum(confirm=False)
        assert result["status"] == "error"
        assert result["error"] == "confirmation_required"

    def test_vacuum_with_confirm_succeeds(self, service):
        """Case 10: Vacuum with confirm should succeed."""
        result = service.vacuum(confirm=True)
        assert result["status"] == "vacuumed"
        assert "freed_bytes" in result
        assert "new_size" in result

    def test_vacuum_no_database(self, tmp_path):
        """Vacuum with no database should return no_database."""
        # Create minimal project structure
        (tmp_path / ".researchtrace").mkdir()
        (tmp_path / ".researchtrace" / "objects").mkdir()

        svc = StorageService(tmp_path)
        result = svc.vacuum(confirm=True)
        assert result["status"] == "no_database"


class TestStorageOrphanDetection:
    """Orphan detection tests."""

    def test_orphan_returns_structure(self, service):
        """Case 11: find_orphans should return proper structure."""
        result = service.find_orphans()

        assert "unreferenced_objects" in result
        assert "missing_objects" in result
        assert "orphan_artifact_records" in result
        assert "orphan_run_object_references" in result
        assert "orphan_export_references" in result
        assert "orphan_log_references" in result
        assert "stale_temporary_objects" in result
        assert "summary" in result

    def test_orphan_unreferenced_object(self, service, project):
        """Unreferenced objects should appear in orphan report."""
        store = ObjectStore(project / ".researchtrace" / "objects")
        store.store_bytes(b"orphan data")

        result = service.find_orphans()
        assert len(result["unreferenced_objects"]) >= 1
        assert result["unreferenced_objects"][0]["safe_action"] == "delete"


class TestStorageCLIAndAPI:
    """CLI and API consistency tests."""

    def test_stats_structure(self, service):
        """Case 13: Stats should return all required fields for CLI/API."""
        stats = service.stats()

        # All fields required by formal DTO
        required_fields = [
            "schema_version", "generated_at", "project_root", "project_name",
            "db_path", "db_size_bytes", "object_count", "total_size",
            "referenced_objects", "unreferenced_objects", "missing_objects",
            "orphan_database_records", "reclaimable_size", "running_run_count",
        ]
        for field in required_fields:
            assert field in stats, f"Missing required field: {field}"

    def test_plan_gc_structure(self, service):
        """plan_gc should return all required fields."""
        plan = service.plan_gc()

        required_fields = [
            "schema_version", "candidate_objects", "protected_objects",
            "missing_objects", "reclaimable_size", "running_run_count",
            "safe_to_execute", "reasons",
        ]
        for field in required_fields:
            assert field in plan, f"Missing required field: {field}"

    def test_orphans_structure(self, service):
        """find_orphans should return all required fields."""
        orphans = service.find_orphans()

        required_fields = [
            "schema_version", "generated_at",
            "unreferenced_objects", "missing_objects",
            "orphan_artifact_records", "orphan_run_object_references",
            "orphan_export_references", "orphan_log_references",
            "stale_temporary_objects", "summary",
        ]
        for field in required_fields:
            assert field in orphans, f"Missing required field: {field}"
