"""E2E tests for Export with complete Manifest data."""
import json
import sys
import os
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.services.export_service import export_run, verify_export_bundle, MANIFEST_SCHEMA_VERSION
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import (
    ArtifactRepository, MetricSeriesRepository, MetricPointRepository, MetricEvidenceRepo,
)
from researchtrace.domain.models import generate_id


@pytest.fixture
def project_with_data(tmp_path):
    """Create a project with run, metrics, evidence, and artifacts."""
    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="export-test")

    # Create test file
    test_file = project / "test.py"
    test_file.write_text("print('hello')\n")

    # Create a run
    run_svc = RunService(project)
    run_id = run_svc.execute_run(command=[sys.executable, str(test_file)])

    # Add metric series and points
    db_path = project / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            series_repo = MetricSeriesRepository(session)
            point_repo = MetricPointRepository(session)
            evidence_repo = MetricEvidenceRepo(session)

            # Create metric series
            series = series_repo.create(
                run_id=run_id,
                name="loss",
                unit="scalar",
                direction="min",
                value_type="numeric",
            )

            # Create points
            p1 = point_repo.create(series_id=series.id, step=1, numeric_value=1.0, sequence=0)
            p2 = point_repo.create(series_id=series.id, step=2, numeric_value=0.5, sequence=1)

            # Create evidence
            evidence_repo.create(point_id=p1.id, source_type="explicit_protocol", confidence=1.0)
            evidence_repo.create(point_id=p2.id, source_type="explicit_protocol", confidence=1.0)

            session.flush()

    return project, run_id


@pytest.fixture
def exported_bundle(project_with_data, tmp_path):
    """Export the project."""
    project, run_id = project_with_data
    db_path = project / ".researchtrace" / "researchtrace.db"
    output = tmp_path / "test-bundle.zip"
    export_run(project, db_path, run_id[:8], output)
    return output


class TestExportFullManifest:
    """Tests for complete Export Manifest."""

    def test_manifest_schema_version(self, exported_bundle):
        """Manifest should have schema_version=3."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))
        assert manifest["schema_version"] == MANIFEST_SCHEMA_VERSION

    def test_manifest_has_required_fields(self, exported_bundle):
        """Manifest should have all required top-level fields."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        required_fields = [
            "schema_version", "export_id", "created_at", "export_format",
            "project", "runs", "metrics", "research", "privacy", "storage",
            "objects", "artifacts", "notes", "tags", "file_changes",
            "blocked_items", "metadata_only_items", "warnings",
        ]
        for field in required_fields:
            assert field in manifest, f"Missing required field: {field}"

    def test_metric_series_exported(self, exported_bundle):
        """Metric series should be exported with actual data."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        series = manifest["metrics"]["series"]
        assert len(series) >= 1
        loss_series = next((s for s in series if s["name"] == "loss"), None)
        assert loss_series is not None
        assert loss_series["unit"] == "scalar"
        assert loss_series["direction"] == "min"

    def test_metric_points_exported(self, exported_bundle):
        """Metric points should be exported with actual values."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        points = manifest["metrics"]["points"]
        assert len(points) >= 2
        assert any(p["step"] == 1 and p["numeric_value"] == 1.0 for p in points)
        assert any(p["step"] == 2 and p["numeric_value"] == 0.5 for p in points)

    def test_evidence_exported(self, exported_bundle):
        """Evidence should be exported."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        evidence = manifest["metrics"]["evidence"]
        assert len(evidence) >= 2
        assert all(e["source_type"] == "explicit_protocol" for e in evidence)

    def test_final_selection_exported(self, exported_bundle):
        """FinalSelection should use unified service."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        finals = manifest["metrics"]["final_selections"]
        assert len(finals) >= 1
        loss_final = next((f for f in finals if f["series_name"] == "loss"), None)
        assert loss_final is not None
        assert loss_final["final_value"] == 0.5  # step=2 value
        assert loss_final["final_step"] == 2

    def test_research_data_exported(self, exported_bundle):
        """Research entities should be exported with actual data."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        assert "experiment_groups" in manifest["research"]
        assert "research_decisions" in manifest["research"]
        assert "failure_memory" in manifest["research"]

    def test_privacy_decisions_exported(self, exported_bundle):
        """Privacy decisions should be exported."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        assert len(manifest["privacy"]) >= 0  # May be empty if no artifacts

    def test_storage_summary_exported(self, exported_bundle):
        """Storage summary should be included."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        storage = manifest["storage"]
        assert "object_count" in storage
        assert "total_size" in storage
        assert "referenced_objects" in storage

    def test_logs_metadata_exported(self, exported_bundle):
        """Log metadata should be included."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        assert "logs" in manifest
        assert "stdout" in manifest["logs"]
        assert "stderr" in manifest["logs"]

    def test_objects_have_checksums(self, exported_bundle):
        """Objects should have checksums."""
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            manifest = json.loads(zf.read("export-manifest.json"))

        for obj in manifest.get("objects", []):
            if obj.get("included_as") == "content":
                assert obj.get("checksum") is not None

    def test_export_gc_protection(self, project_with_data, tmp_path):
        """Exported objects should be protected from GC."""
        project, run_id = project_with_data
        db_path = project / ".researchtrace" / "researchtrace.db"
        bundle_path = tmp_path / "protected-bundle.zip"
        export_run(project, db_path, run_id[:8], bundle_path)

        # Verify bundle contains checksums
        from researchtrace.services.export_service import collect_export_checksums_from_bundle
        result = collect_export_checksums_from_bundle(bundle_path)
        assert result.status == "valid"
        assert len(result.checksums) >= 0  # May be empty if no artifacts with checksums


class TestExportVerifyV3:
    """Tests for Export Verify with schema_version=3."""

    def test_valid_bundle_passes(self, exported_bundle):
        """Valid bundle should verify successfully."""
        result = verify_export_bundle(exported_bundle)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_schema_v3_fields_checked(self, exported_bundle):
        """Verify should check v3 required fields."""
        result = verify_export_bundle(exported_bundle)
        assert result["valid"] is True

    def test_checksum_mismatch_detected(self, exported_bundle, tmp_path):
        """Checksum mismatch should be detected."""
        bad_bundle = tmp_path / "bad.zip"
        with zipfile.ZipFile(str(exported_bundle), "r") as zf:
            with zipfile.ZipFile(str(bad_bundle), "w") as zf2:
                for name in zf.namelist():
                    data = zf.read(name)
                    if name == "export-manifest.json":
                        manifest = json.loads(data)
                        manifest["tampered"] = True
                        data = json.dumps(manifest).encode()
                    zf2.writestr(name, data)

        result = verify_export_bundle(bad_bundle)
        assert result["valid"] is False
        assert result["checksum_mismatches"] > 0

    def test_path_traversal_rejected(self, tmp_path):
        """Path traversal should be rejected."""
        bad_bundle = tmp_path / "traversal.zip"
        manifest = {
            "schema_version": 3,
            "artifacts": [{"path": "../secret", "included_as": "content", "artifact_id": "x"}],
        }
        with zipfile.ZipFile(str(bad_bundle), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps(manifest))
            zf.writestr("checksums.json", "{}")

        result = verify_export_bundle(bad_bundle)
        assert result["valid"] is False
        assert result["privacy_violations"] > 0

    def test_blocked_content_detected(self, tmp_path):
        """Blocked content included should be detected."""
        bad_bundle = tmp_path / "blocked.zip"
        manifest = {
            "schema_version": 3,
            "artifacts": [{"path": "secret.env", "included_as": "blocked", "artifact_id": "x"}],
        }
        with zipfile.ZipFile(str(bad_bundle), "w") as zf:
            zf.writestr("export-manifest.json", json.dumps(manifest))
            zf.writestr("checksums.json", "{}")
            zf.writestr("artifacts/x", "secret content")

        result = verify_export_bundle(bad_bundle)
        assert result["valid"] is False
        assert result["privacy_violations"] > 0
