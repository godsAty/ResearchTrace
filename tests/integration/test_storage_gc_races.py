"""Storage GC race condition tests.

Tests that GC Execute properly re-checks references even when
state changes between Plan and Execute.
"""
import json
import zipfile
import hashlib
from pathlib import Path

import pytest

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.services.storage_service import StorageService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ArtifactRepository
from researchtrace.storage.object_store import ObjectStore
from researchtrace.domain.models import Artifact, generate_id


@pytest.fixture
def project(tmp_path):
    """Create a real initialized project."""
    return ProjectService().init_project(root=tmp_path, name="gc-race-test")


@pytest.fixture
def service(project):
    """Create StorageService for project."""
    return StorageService(project)


@pytest.fixture
def store(project):
    """Create ObjectStore for project."""
    return ObjectStore(project / ".researchtrace" / "objects")


class TestGCPlanToExportRace:
    """Scenario A: Plan → new Export reference → Execute → object survives."""

    def test_gc_execute_skips_object_referenced_by_export_after_plan(self, service, store, project, tmp_path):
        """Object protected by Export created after Plan must survive Execute."""
        # 1. Create an unreferenced object
        unreferenced_data = b"unreferenced data for export race test"
        unreferenced_checksum = store.store_bytes(unreferenced_data)
        assert store.exists(unreferenced_checksum)

        # 2. Generate GC Plan - object should be a candidate
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert unreferenced_checksum in candidate_checksums, "Object should be in GC candidates"

        # 3. Create an Export bundle in formal export directory
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        bundle_path = export_dir / "test-export.zip"
        manifest = {
            "schema_version": 3,
            "export_id": "test-export",
            "artifacts": [
                {
                    "artifact_id": "test-art",
                    "checksum": unreferenced_checksum,
                    "path": "test.txt",
                    "included_as": "content",
                },
            ],
        }
        with zipfile.ZipFile(str(bundle_path), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps(manifest))
            zf.writestr("checksums.json", json.dumps({}))

        # 4. Execute GC with the OLD plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must NOT be deleted
        assert store.exists(unreferenced_checksum), "Object protected by Export must survive"

        # 6. Verify skip reason
        skipped = [s for s in result.get("skipped", []) if s["checksum"] == unreferenced_checksum[:12]]
        assert len(skipped) == 1
        assert "newly_referenced" in skipped[0]["reason"]

        # 7. Idempotent: second execute also safe
        result2 = service.execute_gc(confirm=True, dry_run=False, plan=plan)
        assert store.exists(unreferenced_checksum)

    def test_gc_execute_removes_truly_unreferenced_object(self, service, store, project):
        """Object with no references at all should be removed."""
        # Create unreferenced object
        data = b"truly unreferenced"
        checksum = store.store_bytes(data)

        # Plan and execute
        plan = service.plan_gc()
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # Object should be deleted
        assert not store.exists(checksum)
        assert result["removed_count"] >= 1


class TestGCPlanToArtifactRace:
    """Scenario B: Plan → new Artifact reference → Execute → object survives."""

    def test_gc_execute_skips_object_referenced_by_artifact_after_plan(self, service, store, project):
        """Object protected by Artifact created after Plan must survive Execute."""
        # 1. Create unreferenced object
        data = b"artifact race test data"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums

        # 3. Create Artifact referencing this object
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                art = Artifact(
                    id=generate_id(),
                    checksum=checksum,
                    original_relative_path="<test-artifact>",
                    size_bytes=len(data),
                )
                session.add(art)
                session.flush()

        # 4. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must survive
        assert store.exists(checksum), "Object protected by Artifact must survive"

        # 6. Verify skip
        skipped = [s for s in result.get("skipped", []) if s["checksum"] == checksum[:12]]
        assert len(skipped) == 1
        assert "newly_referenced" in skipped[0]["reason"]


class TestGCPlanToRunningRunRace:
    """Scenario C: Plan → running Run → Execute → objects survive."""

    def test_gc_execute_skips_objects_when_run_becomes_running(self, service, store, project):
        """All objects protected when a Run becomes running after Plan."""
        # 1. Create unreferenced object
        data = b"running run race test"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums

        # 3. Create a running Run with real project ID
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Run
                from researchtrace.storage.repositories import ProjectRepository
                proj_repo = ProjectRepository(session)
                proj = proj_repo.get()
                run = Run(
                    id=generate_id(),
                    project_id=proj.id,
                    command_json='["test"]',
                    display_command="test",
                    status="running",
                )
                session.add(run)
                session.flush()

        # 4. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must survive (running run protection)
        assert store.exists(checksum), "Object must survive when run is running"

        # 6. Verify skip reason
        skipped = [s for s in result.get("skipped", []) if s["checksum"] == checksum[:12]]
        assert len(skipped) == 1


class TestGCAlreadyMissing:
    """Scenario D: Plan → object already missing → Execute → idempotent."""

    def test_gc_execute_reports_already_missing_idempotently(self, service, store, project, tmp_path):
        """Missing object must be reported as already_missing, not deleted."""
        # 1. Create object and get it into a plan
        data = b"will be deleted externally"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums

        # 2. Delete object externally (simulating race)
        obj_path = store.retrieve(checksum)
        obj_path.unlink()
        assert not store.exists(checksum)

        # 3. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 4. Must report already_missing, not crash or fake delete
        skipped = [s for s in result.get("skipped", []) if s["checksum"] == checksum[:12]]
        assert len(skipped) == 1
        assert "already_missing" in skipped[0]["reason"]
        assert checksum[:12] not in result.get("removed", [])

        # 5. Idempotent: second execute also stable
        result2 = service.execute_gc(confirm=True, dry_run=False, plan=plan)
        skipped2 = [s for s in result2.get("skipped", []) if s["checksum"] == checksum[:12]]
        assert len(skipped2) == 1
