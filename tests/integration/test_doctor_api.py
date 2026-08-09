"""API contract tests for Doctor endpoint."""
import pytest
from pathlib import Path

from researchtrace.services.project_service import ProjectService


@pytest.fixture
def initialized_project(tmp_path):
    """Create an initialized project."""
    return ProjectService().init_project(root=tmp_path, name="doctor-test")


@pytest.fixture
def client(initialized_project):
    from fastapi.testclient import TestClient
    from researchtrace.api.app import create_app

    app = create_app(initialized_project)
    with TestClient(app) as test_client:
        yield test_client


class TestDoctorAPI:
    """Test Doctor API endpoint."""

    def test_doctor_returns_200(self, client):
        """Doctor endpoint should return 200."""
        r = client.get("/api/v1/doctor")
        assert r.status_code == 200

    def test_doctor_has_required_fields(self, client):
        """Response should have all required fields."""
        r = client.get("/api/v1/doctor")
        assert r.status_code == 200
        data = r.json()
        assert "schema_version" in data
        assert "generated_at" in data
        assert "overall_status" in data
        assert "checks" in data
        assert "warnings" in data

    def test_doctor_overall_status_is_string(self, client):
        """overall_status should be a string (healthy/degraded/unhealthy)."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        assert data["overall_status"] in ("healthy", "degraded", "unhealthy")

    def test_doctor_checks_is_list(self, client):
        """checks should be a list."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        assert isinstance(data["checks"], list)
        assert len(data["checks"]) > 0

    def test_doctor_check_has_required_fields(self, client):
        """Each check should have required fields."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        for check in data["checks"]:
            assert "code" in check
            assert "status" in check
            assert "message" in check

    def test_doctor_check_status_values(self, client):
        """Check status should be ok/warning/error."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        for check in data["checks"]:
            assert check["status"] in ("ok", "warning", "error")

    def test_doctor_does_not_leak_traceback(self, client):
        """Doctor should not leak internal tracebacks."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        content = str(data)
        # Should not contain Python tracebacks
        assert "Traceback" not in content
        assert "Traceback (most recent call last)" not in content

    def test_doctor_schema_version(self, client):
        """schema_version should be 1."""
        r = client.get("/api/v1/doctor")
        data = r.json()
        assert data["schema_version"] == 1
