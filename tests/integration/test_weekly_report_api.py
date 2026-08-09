"""API contract tests for Weekly Report format validation."""
import pytest
from pathlib import Path

from researchtrace.services.project_service import ProjectService


@pytest.fixture
def initialized_project(tmp_path):
    """Create an initialized project."""
    return ProjectService().init_project(root=tmp_path, name="report-test")


@pytest.fixture
def client(initialized_project):
    from fastapi.testclient import TestClient
    from researchtrace.api.app import create_app

    app = create_app(initialized_project)
    with TestClient(app) as test_client:
        yield test_client


class TestWeeklyReportFormatContract:
    """Test Weekly Report API format validation."""

    def test_default_format_is_markdown(self, client):
        """Default format should be markdown."""
        r = client.get("/api/v1/reports/weekly")
        assert r.status_code == 200
        data = r.json()
        assert data["format"] == "markdown"
        assert "content" in data

    def test_explicit_markdown(self, client):
        """Explicit format=markdown should work."""
        r = client.get("/api/v1/reports/weekly?format=markdown")
        assert r.status_code == 200
        data = r.json()
        assert data["format"] == "markdown"

    def test_json_format(self, client):
        """format=json should return valid JSON content."""
        r = client.get("/api/v1/reports/weekly?format=json")
        assert r.status_code == 200
        data = r.json()
        assert data["format"] == "json"
        content = data["content"]
        parsed = __import__("json").loads(content)
        assert "report_type" in parsed

    def test_html_format(self, client):
        """format=html should return HTML content."""
        r = client.get("/api/v1/reports/weekly?format=html")
        assert r.status_code == 200
        data = r.json()
        assert data["format"] == "html"
        assert "<!DOCTYPE html>" in data["content"]

    def test_invalid_format_rejected(self, client):
        """format=bogus should return 422."""
        r = client.get("/api/v1/reports/weekly?format=bogus")
        assert r.status_code == 422
        data = r.json()
        assert "error" in data.get("detail", {})

    def test_response_has_required_fields(self, client):
        """Response should have all required fields."""
        r = client.get("/api/v1/reports/weekly?format=markdown")
        assert r.status_code == 200
        data = r.json()
        assert "report_type" in data
        assert "start_date" in data
        assert "end_date" in data
        assert "format" in data
        assert "content" in data

    def test_report_type_is_weekly(self, client):
        """report_type should always be 'weekly'."""
        r = client.get("/api/v1/reports/weekly")
        assert r.status_code == 200
        data = r.json()
        assert data["report_type"] == "weekly"
