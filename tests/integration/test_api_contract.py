"""API contract tests - verify all required endpoints exist and return correct structures."""

import pytest

from researchtrace.services.project_service import ProjectService


@pytest.fixture
def initialized_project(tmp_path):
    """Create a real initialized project."""
    return ProjectService().init_project(root=tmp_path, name="test-project")


@pytest.fixture
def client(initialized_project):
    from fastapi.testclient import TestClient

    from researchtrace.api.app import create_app

    app = create_app(initialized_project)
    with TestClient(app) as test_client:
        yield test_client


class TestAPIContract:
    """Verify all required API endpoints exist and return correct status codes."""

    # Health
    def test_health(self, client):
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert "version" in r.json()

    # Project
    def test_project(self, client):
        r = client.get("/api/v1/project")
        assert r.status_code == 200

    # Runs
    def test_runs_list(self, client):
        r = client.get("/api/v1/runs")
        assert r.status_code == 200

    # Settings
    def test_settings(self, client):
        r = client.get("/api/v1/settings")
        assert r.status_code == 200

    # Groups CRUD
    def test_groups_list(self, client):
        r = client.get("/api/v1/groups")
        assert r.status_code == 200

    def test_groups_create(self, client):
        r = client.post("/api/v1/groups", json={"name": "test", "group_type": "baseline"})
        assert r.status_code in (200, 201)

    # Decisions CRUD
    def test_decisions_list(self, client):
        r = client.get("/api/v1/decisions")
        assert r.status_code == 200

    def test_decisions_create(self, client):
        r = client.post("/api/v1/decisions", json={"question": "Q", "decision": "D"})
        assert r.status_code in (200, 201)

    # Failures CRUD
    def test_failures_list(self, client):
        r = client.get("/api/v1/failures")
        assert r.status_code == 200

    def test_failures_create(self, client):
        r = client.post("/api/v1/failures", json={"category": "convergence"})
        assert r.status_code in (200, 201)

    # Privacy
    def test_privacy_summary(self, client):
        r = client.get("/api/v1/privacy/summary")
        assert r.status_code == 200

    def test_privacy_scan_post(self, client):
        r = client.post("/api/v1/privacy/scan", json={"run_id": "nonexistent"})
        # Should return 404 for nonexistent run, not 500
        assert r.status_code in (404, 400, 422)

    # Storage
    def test_storage_stats(self, client):
        r = client.get("/api/v1/storage/stats")
        assert r.status_code == 200

    def test_storage_gc_requires_confirm(self, client):
        r = client.post("/api/v1/storage/gc", json={})
        assert r.status_code == 400

    def test_storage_vacuum_requires_confirm(self, client):
        r = client.post("/api/v1/storage/vacuum", json={})
        assert r.status_code == 400

    def test_storage_orphans(self, client):
        r = client.get("/api/v1/storage/orphans")
        assert r.status_code == 200

    # Compare
    def test_compare_requires_ids(self, client):
        r = client.get("/api/v1/compare")
        assert r.status_code in (400, 422)

    # SPA security
    def test_unknown_api_returns_json_404(self, client):
        r = client.get("/api/v1/does-not-exist")
        assert r.status_code == 404
        assert "application/json" in r.headers.get("content-type", "")
        data = r.json()
        error = data.get("error", data.get("detail", {}).get("error", {}))
        assert error.get("code") in ("not_found", "api_not_found")

    def test_unknown_non_api_returns_spa(self, client):
        r = client.get("/runs/some-id")
        # Should return 200 (SPA) or 404 (no static files), not 500
        assert r.status_code in (200, 404)

    # Notes
    def test_notes_endpoint_exists(self, client):
        # POST to a non-existent run should return 404, not 500
        r = client.post(
            "/api/v1/runs/nonexistent123/notes", json={"body": "test", "kind": "general"}
        )
        assert r.status_code in (404, 400, 422)

    # Tags
    def test_tags_endpoint_exists(self, client):
        r = client.post("/api/v1/runs/nonexistent123/tags", json={"tag": "test"})
        assert r.status_code in (404, 400, 422)
