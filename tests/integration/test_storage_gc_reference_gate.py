"""Storage GC reference gate tests.

Tests RunLog lifecycle protection and Export manifest fail-closed semantics.
"""
import json
import zipfile
from pathlib import Path

import pytest

from researchtrace.services.project_service import ProjectService
from researchtrace.services.storage_service import StorageService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.object_store import ObjectStore
from researchtrace.domain.models import Artifact, Run, RunLog, generate_id


@pytest.fixture
def project(tmp_path):
    """Create a real initialized project."""
    return ProjectService().init_project(root=tmp_path, name="gc-gate-test")


@pytest.fixture
def service(project):
    """Create StorageService for project."""
    return StorageService(project)


@pytest.fixture
def store(project):
    """Create ObjectStore for project."""
    return ObjectStore(project / ".researchtrace" / "objects")


class TestRunLogLifecycleProtection:
    """RunLog lifecycle protection tests."""

    def test_gc_execute_skips_object_referenced_by_finalized_runlog(self, service, store, project):
        """Object protected by finalized RunLog must survive Execute."""
        # 1. Create unreferenced object
        data = b"finalized runlog test"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums

        # 3. Create finalized RunLog referencing this object
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.storage.repositories import ProjectRepository
                proj_repo = ProjectRepository(session)
                proj = proj_repo.get()

                # Create a Run first
                run = Run(
                    id=generate_id(),
                    project_id=proj.id,
                    command_json='["test"]',
                    display_command="test",
                    status="succeeded",
                )
                session.add(run)
                session.flush()

                # Create finalized RunLog
                runlog = RunLog(
                    id=generate_id(),
                    run_id=run.id,
                    stream="stdout",
                    state="finalized",
                    object_checksum=checksum,
                    finalized=True,
                )
                session.add(runlog)
                session.flush()

        # 4. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must survive
        assert store.exists(checksum), "Object protected by finalized RunLog must survive"

        # 6. Verify skip
        skipped = [s for s in result.get("skipped", []) if s["checksum"] == checksum[:12]]
        assert len(skipped) == 1
        assert "newly_referenced" in skipped[0]["reason"]

    def test_gc_execute_protects_writing_runlog(self, service, store, project):
        """All objects protected when RunLog is in writing state."""
        # 1. Create unreferenced object
        data = b"writing runlog test"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums

        # 3. Create writing RunLog
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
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

                runlog = RunLog(
                    id=generate_id(),
                    run_id=run.id,
                    stream="stdout",
                    state="writing",
                )
                session.add(runlog)
                session.flush()

        # 4. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must survive
        assert store.exists(checksum), "Object must survive when RunLog is writing"

    def test_gc_execute_protects_finalizing_runlog(self, service, store, project):
        """All objects protected when RunLog is finalizing."""
        data = b"finalizing runlog test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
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

                runlog = RunLog(
                    id=generate_id(),
                    run_id=run.id,
                    stream="stderr",
                    state="finalizing",
                )
                session.add(runlog)
                session.flush()

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)
        assert store.exists(checksum), "Object must survive when RunLog is finalizing"

    def test_gc_execute_protects_failed_runlog_evidence(self, service, store, project):
        """All objects protected when RunLog is in failed state."""
        data = b"failed runlog test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.storage.repositories import ProjectRepository
                proj_repo = ProjectRepository(session)
                proj = proj_repo.get()

                run = Run(
                    id=generate_id(),
                    project_id=proj.id,
                    command_json='["test"]',
                    display_command="test",
                    status="failed",
                )
                session.add(run)
                session.flush()

                runlog = RunLog(
                    id=generate_id(),
                    run_id=run.id,
                    stream="stdout",
                    state="failed",
                    warning="Log write failed",
                )
                session.add(runlog)
                session.flush()

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)
        assert store.exists(checksum), "Object must survive when RunLog is failed"

    def test_gc_execute_protects_recoverable_runlog_evidence(self, service, store, project):
        """All objects protected when RunLog is recoverable."""
        data = b"recoverable runlog test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.storage.repositories import ProjectRepository
                proj_repo = ProjectRepository(session)
                proj = proj_repo.get()

                run = Run(
                    id=generate_id(),
                    project_id=proj.id,
                    command_json='["test"]',
                    display_command="test",
                    status="failed",
                )
                session.add(run)
                session.flush()

                runlog = RunLog(
                    id=generate_id(),
                    run_id=run.id,
                    stream="stderr",
                    state="recovered",
                    recovery_status="resubmitted_for_persistence",
                )
                session.add(runlog)
                session.flush()

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)
        assert store.exists(checksum), "Object must survive when RunLog is recovered"


class TestExportSafety:
    """Export safety tests."""

    def test_gc_ignores_non_researchtrace_user_zip(self, service, store, project):
        """User data ZIPs must NOT be treated as formal exports."""
        # 1. Create unreferenced object
        data = b"user data test"
        checksum = store.store_bytes(data)

        # 2. Create a user ZIP in project root (NOT in .researchtrace/exports/)
        user_zip = project / "data" / "dataset.zip"
        user_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(str(user_zip), "w") as zf:
            zf.writestr("data.csv", "col1,col2\n1,2\n")

        # 3. Generate GC Plan - object should still be a candidate
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum in candidate_checksums, "User ZIP must not protect objects"

        # 4. Execute GC
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object should be deleted (not protected by user ZIP)
        assert not store.exists(checksum), "Object should be deleted (not protected by user ZIP)"

    def test_gc_fails_closed_for_corrupt_export(self, service, store, project):
        """Corrupt export bundle must cause fail-closed (objects not deleted)."""
        # 1. Create unreferenced object
        data = b"corrupt export test"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        # 3. Create corrupt export in formal directory
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        corrupt_zip = export_dir / "corrupt.zip"
        corrupt_zip.write_bytes(b"this is not a valid zip")

        # 4. Execute GC
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Object must NOT be deleted (fail-closed for corrupt bundle)
        assert store.exists(checksum), "Object must survive when formal Export is corrupt"
        assert result["removed_count"] == 0, "No objects should be removed when Export is corrupt"

    def test_gc_fails_closed_for_invalid_manifest(self, service, store, project):
        """Export with invalid manifest must not crash or leak."""
        # 1. Create unreferenced object
        data = b"invalid manifest test"
        checksum = store.store_bytes(data)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        # 3. Create export with invalid manifest
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        bad_zip = export_dir / "bad-manifest.zip"
        with zipfile.ZipFile(str(bad_zip), "w") as zf:
            zf.writestr("export-manifest.json", "not valid json{")

        # 4. Execute GC - should not crash
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Should complete without error
        assert result["status"] == "completed"

    def test_gc_protects_object_in_valid_export(self, service, store, project):
        """Object referenced by valid export must be protected."""
        # 1. Create object
        data = b"valid export test"
        checksum = store.store_bytes(data)

        # 2. Create valid export in formal directory
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        valid_zip = export_dir / "valid.zip"
        manifest = {
            "schema_version": 3,
            "export_id": "test-export",
            "artifacts": [
                {
                    "artifact_id": "test-art",
                    "checksum": checksum,
                    "path": "test.txt",
                    "included_as": "content",
                },
            ],
        }
        with zipfile.ZipFile(str(valid_zip), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps(manifest))
            zf.writestr("checksums.json", json.dumps({}))

        # 3. Generate GC Plan
        plan = service.plan_gc()

        # 4. Object should NOT be in candidates (protected by export)
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum not in candidate_checksums, "Object protected by export must not be in GC candidates"


class TestExportFailClosed:
    """Tests for Export fail-closed semantics."""

    def test_gc_execute_skips_all_candidates_when_formal_export_zip_is_corrupt(self, service, store, project):
        """Corrupt Export ZIP must cause all candidates to be skipped."""
        # 1. Create unreferenced objects
        data1 = b"corrupt export test 1"
        checksum1 = store.store_bytes(data1)
        data2 = b"corrupt export test 2"
        checksum2 = store.store_bytes(data2)

        # 2. Generate GC Plan
        plan = service.plan_gc()
        candidate_checksums = [c["checksum"] for c in plan["candidate_objects"]]
        assert checksum1 in candidate_checksums
        assert checksum2 in candidate_checksums

        # 3. Create corrupt Export in formal directory (Plan after)
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        corrupt_zip = export_dir / "corrupt.zip"
        corrupt_zip.write_bytes(b"this is not a valid zip file content")

        # 4. Execute GC with old plan
        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # 5. Objects must NOT be deleted (fail-closed)
        assert store.exists(checksum1), "Object must survive when formal Export is corrupt"
        assert store.exists(checksum2), "Object must survive when formal Export is corrupt"

        # 6. Verify all candidates were skipped
        assert result["removed_count"] == 0, "No objects should be removed when Export is corrupt"
        assert result["skipped_count"] >= 2

        # 7. Verify skip reasons mention export
        skipped_reasons = [s["reason"] for s in result.get("skipped", [])]
        assert any("indeterminate" in r or "referenced" in r for r in skipped_reasons)

    def test_gc_execute_skips_all_candidates_when_manifest_is_missing(self, service, store, project):
        """Export ZIP without manifest must cause all candidates to be skipped."""
        data = b"missing manifest test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        no_manifest_zip = export_dir / "no-manifest.zip"
        with zipfile.ZipFile(str(no_manifest_zip), "w") as zf:
            zf.writestr("some-other-file.txt", "data")

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        assert store.exists(checksum), "Object must survive when manifest is missing"
        assert result["removed_count"] == 0

    def test_gc_execute_skips_all_candidates_when_manifest_json_is_invalid(self, service, store, project):
        """Export with invalid JSON manifest must cause all candidates to be skipped."""
        data = b"invalid json test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        bad_json_zip = export_dir / "bad-json.zip"
        with zipfile.ZipFile(str(bad_json_zip), "w") as zf:
            zf.writestr("export-manifest.json", "not valid json{")

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        assert store.exists(checksum), "Object must survive when manifest JSON is invalid"
        assert result["removed_count"] == 0

    def test_gc_execute_skips_all_candidates_when_manifest_schema_is_invalid(self, service, store, project):
        """Export with invalid schema must cause all candidates to be skipped."""
        data = b"invalid schema test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        bad_schema_zip = export_dir / "bad-schema.zip"
        with zipfile.ZipFile(str(bad_schema_zip), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps({
                "schema_version": 999,
                "artifacts": [{"checksum": "invalid"}],
            }))

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        assert store.exists(checksum), "Object must survive when schema is invalid"
        assert result["removed_count"] == 0

    def test_gc_execute_skips_all_candidates_when_checksum_is_invalid(self, service, store, project):
        """Export with invalid checksum must cause all candidates to be skipped."""
        data = b"invalid checksum test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        bad_checksum_zip = export_dir / "bad-checksum.zip"
        with zipfile.ZipFile(str(bad_checksum_zip), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps({
                "schema_version": 3,
                "artifacts": [{"checksum": "short"}],
            }))

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        assert store.exists(checksum), "Object must survive when checksum is invalid"
        assert result["removed_count"] == 0

    def test_gc_execute_can_remove_unreferenced_when_valid_export_does_not_reference(self, service, store, project):
        """Valid export that does NOT reference candidate should allow deletion."""
        data = b"unreferenced in valid export"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        # Create valid export that references a DIFFERENT object
        export_dir = project / ".researchtrace" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        valid_zip = export_dir / "valid.zip"
        with zipfile.ZipFile(str(valid_zip), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps({
                "schema_version": 3,
                "export_id": "test-export",
                "artifacts": [
                    {"artifact_id": "other-art", "checksum": "a" * 64, "path": "other.txt", "included_as": "content"}
                ],
            }))

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # Object should be deleted (valid export does not reference it)
        assert not store.exists(checksum), "Object should be deleted when valid export does not reference it"
        assert result["removed_count"] >= 1

    def test_gc_ignores_corrupt_user_zip_outside_formal_directory(self, service, store, project):
        """Corrupt ZIP outside formal Export directory must not affect GC."""
        data = b"user zip test"
        checksum = store.store_bytes(data)

        plan = service.plan_gc()
        assert checksum in [c["checksum"] for c in plan["candidate_objects"]]

        # Create corrupt ZIP in user data directory
        user_dir = project / "data"
        user_dir.mkdir(parents=True, exist_ok=True)
        user_zip = user_dir / "dataset.zip"
        user_zip.write_bytes(b"not a valid zip")

        result = service.execute_gc(confirm=True, dry_run=False, plan=plan)

        # Object should be deleted (user ZIP is ignored)
        assert not store.exists(checksum), "Object should be deleted (user ZIP ignored)"
        assert result["removed_count"] >= 1
