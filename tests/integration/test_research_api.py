"""Integration tests for Research API endpoints."""

import pytest

from researchtrace.domain.models import Run
from researchtrace.services.project_service import ProjectService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ProjectRepository


@pytest.fixture
def initialized_project(tmp_path):
    """Create a real initialized project for API testing."""
    return ProjectService().init_project(root=tmp_path, name="test-project")


@pytest.fixture
def client(initialized_project):
    """Create a FastAPI TestClient with real project."""
    from fastapi.testclient import TestClient

    from researchtrace.api.app import create_app

    app = create_app(initialized_project)
    with TestClient(app) as test_client:
        yield test_client


class TestResearchAPIGroups:
    def test_create_group(self, client):
        resp = client.post("/api/v1/groups", json={"name": "baseline", "group_type": "baseline"})
        assert resp.status_code in (200, 201)
        data = resp.json()
        assert data["name"] == "baseline"

    def test_list_groups(self, client):
        client.post("/api/v1/groups", json={"name": "g1"})
        resp = client.get("/api/v1/groups")
        assert resp.status_code == 200
        data = resp.json()
        assert "data" in data
        assert "pagination" in data
        assert len(data["data"]) >= 1

    def test_get_group(self, client):
        resp = client.post("/api/v1/groups", json={"name": "g1"})
        group_id = resp.json()["id"]
        resp = client.get(f"/api/v1/groups/{group_id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "g1"

    def test_delete_group(self, client):
        resp = client.post("/api/v1/groups", json={"name": "temp"})
        group_id = resp.json()["id"]
        resp = client.delete(f"/api/v1/groups/{group_id}")
        assert resp.status_code == 200

    def test_nonexistent_group_404(self, client):
        resp = client.get("/api/v1/groups/00000000000000000000000000000000")
        assert resp.status_code == 404


class TestResearchAPIDecisions:
    def test_create_decision(self, client):
        resp = client.post("/api/v1/decisions", json={"question": "Which lr?", "decision": "0.001"})
        assert resp.status_code in (200, 201)
        assert resp.json()["question"] == "Which lr?"

    def test_list_decisions(self, client):
        client.post("/api/v1/decisions", json={"question": "Q?", "decision": "D"})
        resp = client.get("/api/v1/decisions")
        assert resp.status_code == 200
        data = resp.json()
        assert "data" in data
        assert "pagination" in data
        assert len(data["data"]) >= 1

    def test_get_decision(self, client):
        resp = client.post("/api/v1/decisions", json={"question": "Q?", "decision": "D"})
        did = resp.json()["id"]
        resp = client.get(f"/api/v1/decisions/{did}")
        assert resp.status_code == 200

    def test_link_and_idempotent_unlink_resolve_all_ids(self, client, initialized_project):
        run_id = "bbbbbbbb-1111-4111-8111-111111111111"
        db_path = initialized_project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
            project = ProjectRepository(session).get()
            assert project is not None
            session.add(Run(id=run_id, project_id=project.id))

        created = client.post("/api/v1/decisions", json={"question": "Q?", "decision": "D"})
        assert created.status_code == 200
        decision_id = created.json()["id"]
        linked = client.post(f"/api/v1/decisions/{decision_id}/evidence/{run_id.replace('-', '')}")
        assert linked.status_code == 200
        shown = client.get(f"/api/v1/decisions/{decision_id.replace('-', '')}")
        assert shown.json()["evidence"][0]["run_id"] == run_id

        path = f"/api/v1/decisions/{decision_id[:8]}/evidence/{run_id[:8]}"
        assert client.delete(path).json()["status"] == "unlinked"
        second = client.delete(path)
        assert second.status_code == 200
        assert second.json()["status"] == "already_unlinked"


class TestResearchAPIFailures:
    def test_create_failure(self, client):
        resp = client.post(
            "/api/v1/failures", json={"category": "convergence", "root_cause": "lr too high"}
        )
        assert resp.status_code in (200, 201)
        assert resp.json()["category"] == "convergence"

    def test_list_failures(self, client):
        client.post("/api/v1/failures", json={"category": "data"})
        resp = client.get("/api/v1/failures")
        assert resp.status_code == 200
        data = resp.json()
        assert "data" in data
        assert "pagination" in data

    def test_full_crud_preserves_all_dto_fields(self, client):
        created = client.post(
            "/api/v1/failures",
            json={
                "title": "Training diverged",
                "category": "convergence",
                "symptom": "loss=nan",
                "root_cause": "learning rate",
                "attempt": "lowered lr",
                "result": "stable",
                "retry_condition": "new data",
            },
        )
        assert created.status_code == 200
        failure = created.json()
        assert failure == {
            **failure,
            "title": "Training diverged",
            "category": "convergence",
            "symptom": "loss=nan",
            "root_cause": "learning rate",
            "attempt": "lowered lr",
            "result": "stable",
            "retry_condition": "new data",
            "run_id": None,
            "status": "active",
        }

        updated = client.patch(
            f"/api/v1/failures/{failure['id'].replace('-', '')}",
            json={"title": "Resolved divergence", "status": "resolved"},
        )
        assert updated.status_code == 200
        assert updated.json()["title"] == "Resolved divergence"
        assert updated.json()["status"] == "resolved"
        assert updated.json()["updated_at"] is not None

        shown = client.get(f"/api/v1/failures/{failure['id'][:8]}")
        assert shown.status_code == 200
        assert shown.json()["attempt"] == "lowered lr"
        assert client.delete(f"/api/v1/failures/{failure['id']}").status_code == 200
        assert client.get(f"/api/v1/failures/{failure['id']}").status_code == 404

    def test_run_id_forms_and_errors(self, client, initialized_project):
        run_ids = [
            "aaaaaaaa-1111-4111-8111-111111111111",
            "aaaaaaaa-2222-4222-8222-222222222222",
        ]
        db_path = initialized_project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
            project = ProjectRepository(session).get()
            assert project is not None
            session.add_all([Run(id=run_id, project_id=project.id) for run_id in run_ids])

        for supplied in (run_ids[0], run_ids[0].replace("-", ""), "aaaaaaaa-1"):
            response = client.post(
                "/api/v1/failures",
                json={"category": "code", "run_id": supplied},
            )
            assert response.status_code == 200
            assert response.json()["run_id"] == run_ids[0]

        missing = client.post(
            "/api/v1/failures",
            json={"category": "code", "run_id": "deadbeef"},
        )
        assert missing.status_code == 404
        ambiguous = client.post(
            "/api/v1/failures",
            json={"category": "code", "run_id": "aaaa"},
        )
        assert ambiguous.status_code == 409
        assert ambiguous.json()["error"]["candidate_count"] == 2
