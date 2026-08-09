"""Integration tests for API endpoints."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def project_with_data(tmp_path):
    """Create a project with some run data."""
    subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"], cwd=str(tmp_path), capture_output=True
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(tmp_path), capture_output=True)

    from researchtrace.services.project_service import ProjectService

    ProjectService().init_project(root=tmp_path, name="api-test")

    # Run two experiments to ensure compare has data
    script = tmp_path / "test.py"
    script.write_text(
        'print(\'hello\')\nprint(\'RTRACE_METRIC {"name":"accuracy","value":0.95}\')\n'
    )
    import os

    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parent.parent.parent / "src")
    subprocess.run(
        [sys.executable, "-m", "researchtrace.cli.app", "run", "--", sys.executable, str(script)],
        cwd=str(tmp_path),
        capture_output=True,
        env=env,
        timeout=30,
    )
    # Create a second run with different metrics
    script2 = tmp_path / "test2.py"
    script2.write_text(
        'print(\'world\')\nprint(\'RTRACE_METRIC {"name":"accuracy","value":0.90}\')\n'
    )
    subprocess.run(
        [sys.executable, "-m", "researchtrace.cli.app", "run", "--", sys.executable, str(script2)],
        cwd=str(tmp_path),
        capture_output=True,
        env=env,
        timeout=30,
    )
    return tmp_path


@pytest.fixture
def client(project_with_data):
    """Create a TestClient for the API."""
    from researchtrace.api.app import create_app
    from fastapi.testclient import TestClient

    app = create_app(project_with_data)
    with TestClient(app) as c:
        yield c


class TestHealthEndpoint:
    def test_health(self, client):
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert "version" in r.json()


class TestProjectEndpoint:
    def test_get_project(self, client):
        r = client.get("/api/v1/project")
        assert r.status_code == 200
        assert r.json()["name"] == "api-test"


class TestRunsEndpoints:
    def test_list_runs(self, client):
        r = client.get("/api/v1/runs")
        assert r.status_code == 200
        data = r.json()
        assert "runs" in data
        assert "total" in data

    def test_get_run(self, client):
        r = client.get("/api/v1/runs")
        runs = r.json()["runs"]
        assert len(runs) >= 1
        run_id = runs[0]["id"]

        r = client.get(f"/api/v1/runs/{run_id}")
        assert r.status_code == 200
        assert r.json()["id"] == run_id

    def test_get_run_metrics(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.get(f"/api/v1/runs/{run_id}/metrics")
        assert r.status_code == 200
        metrics = r.json()
        assert isinstance(metrics, list)

    def test_get_run_artifacts(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.get(f"/api/v1/runs/{run_id}/artifacts")
        assert r.status_code == 200

    def test_get_run_files(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.get(f"/api/v1/runs/{run_id}/files")
        assert r.status_code == 200

    def test_get_run_logs(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.get(f"/api/v1/runs/{run_id}/logs/stdout")
        assert r.status_code == 200
        assert "content" in r.json()

    def test_run_not_found(self, client):
        r = client.get("/api/v1/runs/deadbeef")
        assert r.status_code == 404


class TestNotesEndpoints:
    def test_add_note(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.post(
            f"/api/v1/runs/{run_id}/notes", json={"body": "Test note", "kind": "observation"}
        )
        assert r.status_code == 200
        assert r.json()["body"] == "Test note"

    def test_list_notes(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        client.post(f"/api/v1/runs/{run_id}/notes", json={"body": "Note 1"})

        r = client.get(f"/api/v1/runs/{run_id}")
        notes = r.json()["notes"]
        assert len(notes) >= 1


class TestTagsEndpoints:
    def test_add_tag(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        r = client.post(f"/api/v1/runs/{run_id}/tags", json={"tag": "baseline"})
        assert r.status_code == 200

    def test_remove_tag(self, client):
        r = client.get("/api/v1/runs")
        run_id = r.json()["runs"][0]["id"]

        client.post(f"/api/v1/runs/{run_id}/tags", json={"tag": "test"})
        r = client.delete(f"/api/v1/runs/{run_id}/tags/test")
        assert r.status_code == 200


class TestCompareEndpoint:
    def test_compare_two_runs(self, client):
        """Compare with 2 valid run IDs should return 200."""
        r = client.get("/api/v1/runs")
        runs = r.json()["runs"]
        if len(runs) < 2:
            pytest.skip("Need at least 2 runs for compare")
        ids = ",".join(r["id"] for r in runs[:2])
        r = client.get(f"/api/v1/compare?ids={ids}")
        assert r.status_code == 200
        assert "runs" in r.json()

    def test_compare_single_run_fails(self, client):
        """Compare with only 1 run ID should return 400."""
        r = client.get("/api/v1/runs")
        runs = r.json()["runs"]
        if runs:
            r = client.get(f"/api/v1/compare?ids={runs[0]['id']}")
            assert r.status_code == 400


class TestSettingsEndpoint:
    def test_settings(self, client):
        r = client.get("/api/v1/settings")
        assert r.status_code == 200
        assert "project_name" in r.json()


class TestReportEndpoint:
    def test_weekly_report(self, client):
        r = client.get("/api/v1/reports/weekly")
        assert r.status_code == 200
        assert r.json()["format"] == "markdown"
        assert "content" in r.json()


class TestUTCTimestamps:
    def test_run_timestamps_have_utc(self, client):
        """API timestamps must include UTC offset."""
        r = client.get("/api/v1/runs")
        runs = r.json()["runs"]
        if runs and runs[0].get("started_at"):
            ts = runs[0]["started_at"]
            assert ts.endswith("+00:00") or ts.endswith("Z"), f"Timestamp missing UTC offset: {ts}"
