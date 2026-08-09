"""API contract tests for Artifact Resolver integration.

Tests that all Artifact ID input entry points correctly use the unified Resolver.
"""
import pytest
import sys
from pathlib import Path

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ArtifactRepository
from researchtrace.domain.models import Artifact, generate_id


@pytest.fixture
def project_with_artifacts(tmp_path):
    """Create a project with artifacts for testing."""
    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="resolver-test")

    # Create a test script and run it to generate artifacts
    test_file = project / "test.py"
    test_file.write_text("print('test')\nimport sys\nprint('error', file=sys.stderr)\n")

    run_svc = RunService(project)
    run_id = run_svc.execute_run(command=[sys.executable, str(test_file)])

    return project, run_id


@pytest.fixture
def db_session(project_with_artifacts):
    """Get database session with artifacts."""
    project, _ = project_with_artifacts
    db_path = project / ".researchtrace" / "researchtrace.db"
    db = ProjectDatabase(db_path)
    with get_session(db.session_factory) as session:
        yield session
    db.dispose()


@pytest.fixture
def test_artifacts(db_session):
    """Create test artifacts with known IDs."""
    import uuid

    # Create artifacts with different ID formats
    art1_id = str(uuid.uuid4())
    art2_id = str(uuid.uuid4())

    art1 = Artifact(
        id=art1_id,
        original_relative_path="test1.txt",
        size_bytes=100,
        checksum="a" * 64,
        artifact_kind="text",
        storage_mode="copied",
        classification="text_scan",
        scan_status="scanned",
        content_risk="clean",
        storage_decision="copy_verbatim",
        export_decision="copy_verbatim",
        decision_reason="Clean file",
    )
    art2 = Artifact(
        id=art2_id,
        original_relative_path="test2.txt",
        size_bytes=50,
        checksum="b" * 64,
        artifact_kind="text",
        storage_mode="copied",
        classification="text_scan",
        scan_status="scanned",
        content_risk="clean",
        storage_decision="copy_verbatim",
        export_decision="copy_verbatim",
        decision_reason="Clean file",
    )

    db_session.add(art1)
    db_session.add(art2)
    db_session.commit()

    return {"art1": art1, "art2": art2, "art1_id": art1_id, "art2_id": art2_id}


@pytest.fixture
def client(project_with_artifacts):
    """Create test client."""
    from fastapi.testclient import TestClient
    from researchtrace.api.app import create_app

    project, _ = project_with_artifacts
    app = create_app(project)
    with TestClient(app) as test_client:
        yield test_client


class TestArtifactResolverAPIContract:
    """Test Artifact Resolver integration in API endpoints."""

    def test_artifact_content_canonical(self, client, test_artifacts):
        """Canonical UUID should resolve for content endpoint."""
        art_id = test_artifacts["art1_id"]
        r = client.get(f"/api/v1/artifacts/{art_id}/content")
        # Should succeed or return 404 if no content, not 500
        assert r.status_code in (200, 404)

    def test_artifact_content_prefix(self, client, test_artifacts):
        """Unique prefix should resolve for content endpoint."""
        art_id = test_artifacts["art1_id"]
        prefix = art_id[:8]
        r = client.get(f"/api/v1/artifacts/{prefix}/content")
        # Should resolve or return 404 if no content, not 500
        assert r.status_code in (200, 404)

    def test_artifact_content_missing(self, client):
        """Missing artifact should return 404."""
        import uuid
        fake_id = str(uuid.uuid4())
        r = client.get(f"/api/v1/artifacts/{fake_id}/content")
        assert r.status_code == 404

    def test_artifact_content_invalid(self, client):
        """Invalid artifact ID should return 422."""
        r = client.get("/api/v1/artifacts/abc/content")
        assert r.status_code == 422

    def test_artifact_download_canonical(self, client, test_artifacts):
        """Canonical UUID should resolve for download endpoint."""
        art_id = test_artifacts["art1_id"]
        r = client.get(f"/api/v1/artifacts/{art_id}/download")
        # Should succeed or return 404 if no content, not 500
        assert r.status_code in (200, 404)

    def test_artifact_download_prefix(self, client, test_artifacts):
        """Unique prefix should resolve for download endpoint."""
        art_id = test_artifacts["art1_id"]
        prefix = art_id[:8]
        r = client.get(f"/api/v1/artifacts/{prefix}/download")
        # Should resolve or return 404 if no content, not 500
        assert r.status_code in (200, 404)

    def test_artifact_download_missing(self, client):
        """Missing artifact should return 404."""
        import uuid
        fake_id = str(uuid.uuid4())
        r = client.get(f"/api/v1/artifacts/{fake_id}/download")
        assert r.status_code == 404

    def test_artifact_download_invalid(self, client):
        """Invalid artifact ID should return 422."""
        r = client.get("/api/v1/artifacts/abc/download")
        assert r.status_code == 422

    def test_privacy_explain_canonical(self, client, test_artifacts):
        """Canonical UUID should resolve for privacy explain."""
        art_id = test_artifacts["art1_id"]
        r = client.get(f"/api/v1/artifacts/{art_id}/privacy")
        assert r.status_code == 200
        data = r.json()
        assert data["data"]["id"] == art_id

    def test_privacy_explain_prefix(self, client, test_artifacts):
        """Unique prefix should resolve for privacy explain."""
        art_id = test_artifacts["art1_id"]
        prefix = art_id[:8]
        r = client.get(f"/api/v1/artifacts/{prefix}/privacy")
        assert r.status_code == 200
        data = r.json()
        assert data["data"]["id"] == art_id

    def test_privacy_explain_missing(self, client):
        """Missing artifact should return 404."""
        import uuid
        fake_id = str(uuid.uuid4())
        r = client.get(f"/api/v1/artifacts/{fake_id}/privacy")
        assert r.status_code == 404

    def test_privacy_explain_invalid(self, client):
        """Invalid artifact ID should return 422."""
        r = client.get("/api/v1/artifacts/abc/privacy")
        assert r.status_code == 422

    def test_privacy_scan_artifact_canonical(self, client, test_artifacts):
        """Canonical UUID should resolve for privacy scan."""
        art_id = test_artifacts["art1_id"]
        r = client.post("/api/v1/privacy/scan", json={"artifact_id": art_id})
        assert r.status_code == 200

    def test_privacy_scan_artifact_prefix(self, client, test_artifacts):
        """Unique prefix should resolve for privacy scan."""
        art_id = test_artifacts["art1_id"]
        prefix = art_id[:8]
        r = client.post("/api/v1/privacy/scan", json={"artifact_id": prefix})
        assert r.status_code == 200

    def test_privacy_scan_artifact_missing(self, client):
        """Missing artifact should return 404."""
        import uuid
        fake_id = str(uuid.uuid4())
        r = client.post("/api/v1/privacy/scan", json={"artifact_id": fake_id})
        assert r.status_code == 404

    def test_privacy_scan_artifact_invalid(self, client):
        """Invalid artifact ID should return 422."""
        r = client.post("/api/v1/privacy/scan", json={"artifact_id": "abc"})
        assert r.status_code == 422

    def test_privacy_scan_run_still_works(self, client, project_with_artifacts):
        """Run-based scan should still work."""
        _, run_id = project_with_artifacts
        r = client.post("/api/v1/privacy/scan", json={"run_id": run_id[:8]})
        assert r.status_code == 200

    def test_privacy_explain_consistency(self, client, test_artifacts):
        """Canonical and prefix should return same artifact."""
        art_id = test_artifacts["art1_id"]
        prefix = art_id[:8]

        r1 = client.get(f"/api/v1/artifacts/{art_id}/privacy")
        r2 = client.get(f"/api/v1/artifacts/{prefix}/privacy")

        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json()["data"]["id"] == r2.json()["data"]["id"]


@pytest.fixture
def ambiguous_artifacts(project_with_artifacts):
    """Create two artifacts with a common 8-character prefix."""
    project, _ = project_with_artifacts
    db_path = project / ".researchtrace" / "researchtrace.db"
    db = ProjectDatabase(db_path)
    with get_session(db.session_factory) as session:
        # Use a fixed prefix that ensures both IDs start with the same 8 chars
        prefix = "aaaaaaaa"
        import uuid
        art1_id = f"{prefix}-{str(uuid.uuid4())[9:]}"
        art2_id = f"{prefix}-{str(uuid.uuid4())[9:]}"

        art1 = Artifact(
            id=art1_id,
            original_relative_path="ambig1.txt",
            size_bytes=100,
            checksum="c" * 64,
            artifact_kind="text",
            storage_mode="copied",
        )
        art2 = Artifact(
            id=art2_id,
            original_relative_path="ambig2.txt",
            size_bytes=100,
            checksum="d" * 64,
            artifact_kind="text",
            storage_mode="copied",
        )

        session.add(art1)
        session.add(art2)
        session.commit()

        return {"art1_id": art1_id, "art2_id": art2_id, "prefix": prefix}

    db.dispose()


class TestArtifactResolverAmbiguousAPI:
    """Test that ambiguous prefix returns 409 across all entry points."""

    def test_artifact_content_ambiguous(self, client, ambiguous_artifacts):
        """Ambiguous prefix should return 409 for content endpoint."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/content")
        assert r.status_code == 409
        data = r.json()
        # FastAPI wraps error in 'detail' field
        assert "ambiguous" in str(data).lower() or "error" in str(data).lower()

    def test_artifact_download_ambiguous(self, client, ambiguous_artifacts):
        """Ambiguous prefix should return 409 for download endpoint."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/download")
        assert r.status_code == 409
        data = r.json()
        assert "ambiguous" in str(data).lower() or "error" in str(data).lower()

    def test_privacy_explain_ambiguous(self, client, ambiguous_artifacts):
        """Ambiguous prefix should return 409 for privacy explain."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/privacy")
        assert r.status_code == 409
        data = r.json()
        assert "ambiguous" in str(data).lower() or "error" in str(data).lower()

    def test_privacy_scan_ambiguous(self, client, ambiguous_artifacts):
        """Ambiguous prefix should return 409 for privacy scan."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.post("/api/v1/privacy/scan", json={"artifact_id": prefix})
        assert r.status_code == 409
        data = r.json()
        assert "ambiguous" in str(data).lower() or "error" in str(data).lower()

    def test_privacy_scan_ambiguous_no_side_effect(self, client, ambiguous_artifacts, db_session):
        """Ambiguous scan should not create any privacy records."""
        prefix = ambiguous_artifacts["prefix"]

        # Count artifacts before
        from researchtrace.domain.models import Artifact
        before_count = db_session.query(Artifact).filter(
            Artifact.scan_status == "scanned"
        ).count()

        r = client.post("/api/v1/privacy/scan", json={"artifact_id": prefix})
        assert r.status_code == 409

        # Count artifacts after - should be same
        after_count = db_session.query(Artifact).filter(
            Artifact.scan_status == "scanned"
        ).count()
        assert after_count == before_count

    def test_ambiguous_explain_no_traceback(self, client, ambiguous_artifacts):
        """Ambiguous error should not contain Traceback."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/privacy")
        assert r.status_code == 409
        # Check response doesn't contain internal details
        content = str(r.json())
        assert "Traceback" not in content
        assert "sqlalchemy" not in content.lower()

    def test_ambiguous_content_no_object_read(self, client, ambiguous_artifacts):
        """Ambiguous content should not return any artifact content."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/content")
        assert r.status_code == 409
        # Should not return 200 with any content
        assert r.status_code != 200

    def test_ambiguous_download_no_file_response(self, client, ambiguous_artifacts):
        """Ambiguous download should not create file response."""
        prefix = ambiguous_artifacts["prefix"]
        r = client.get(f"/api/v1/artifacts/{prefix}/download")
        assert r.status_code == 409
        # Should not return 200 with file
        assert r.status_code != 200
