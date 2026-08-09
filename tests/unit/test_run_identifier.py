"""Run ID validation, ambiguity, wildcard, API, and CLI regression tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from researchtrace.api.app import create_app
from researchtrace.cli.app import app
from researchtrace.domain.models import Run
from researchtrace.exceptions import (
    AmbiguousRunIdError,
    InvalidRunIdError,
    RunNotFoundError,
)
from researchtrace.services.run_resolver import RunIdentifier, RunResolver
from researchtrace.storage.database import ProjectDatabase, get_session, init_database
from researchtrace.storage.repositories import ProjectRepository, RunRepository

if TYPE_CHECKING:
    from pathlib import Path

RUN_A = "aaaaaaaa-1111-4111-8111-111111111111"
RUN_B = "aaaaaaab-2222-4222-8222-222222222222"


@pytest.fixture
def seeded_project(tmp_path: Path) -> Path:
    (tmp_path / ".researchtrace").mkdir()
    (tmp_path / ".researchtrace" / "objects").mkdir()
    (tmp_path / ".researchtrace.toml").write_text('name = "seeded"\n', encoding="utf-8")
    db_path = tmp_path / ".researchtrace" / "researchtrace.db"
    init_database(db_path)
    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        project = ProjectRepository(session).get_or_create("seeded", str(tmp_path))
        for run_id in (RUN_A, RUN_B):
            session.add(
                Run(
                    id=run_id,
                    project_id=project.id,
                    status="succeeded",
                    command_json='["python", "-c", "pass"]',
                    display_command="python -c pass",
                    cwd=str(tmp_path),
                    exit_code=0,
                )
            )
    return tmp_path


@pytest.mark.parametrize(
    "raw",
    ["", "abc", "%", "_", "abcd ", " abcd", "ab/cd", "ab\\cd", "ab?cd", "ab#cd", "gggg", "a" * 37],
)
def test_invalid_run_identifiers(raw: str) -> None:
    with pytest.raises(InvalidRunIdError):
        RunIdentifier.parse(raw)


@pytest.mark.parametrize(
    "raw",
    ["aaaa", "aaaaaaaa", "aaaaaaaa-1111", RUN_A, RUN_A.replace("-", ""), RUN_A.upper()],
)
def test_valid_run_identifiers(raw: str) -> None:
    assert RunIdentifier.parse(raw).value == raw.lower()


def test_resolver_distinguishes_found_missing_and_ambiguous(seeded_project: Path) -> None:
    db_path = seeded_project / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        resolver = RunResolver(session)
        assert resolver.resolve(RUN_A).id == RUN_A
        assert resolver.resolve("aaaaaaaa-1").id == RUN_A
        with pytest.raises(RunNotFoundError):
            resolver.resolve("dead")
        with pytest.raises(AmbiguousRunIdError) as captured:
            resolver.resolve("aaaa")
        assert captured.value.candidate_count == 2


def test_repository_escapes_sql_like_wildcards(seeded_project: Path) -> None:
    db_path = seeded_project / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        repository = RunRepository(session)
        assert repository.get_by_prefix("%") is None
        assert repository.get_by_prefix("_") is None


@pytest.fixture
def api_client(seeded_project: Path):
    with TestClient(create_app(seeded_project)) as client:
        yield client


@pytest.mark.parametrize(
    "method,path,json_body",
    [
        ("get", f"/api/v1/runs/{RUN_A}", None),
        ("get", f"/api/v1/runs/{RUN_A}/metrics", None),
        ("get", f"/api/v1/runs/{RUN_A}/artifacts", None),
        ("get", f"/api/v1/runs/{RUN_A}/files", None),
        ("get", f"/api/v1/runs/{RUN_A}/logs/stdout", None),
        ("post", f"/api/v1/runs/{RUN_A}/notes", {"body": "note"}),
        ("post", f"/api/v1/runs/{RUN_A}/tags", {"tag": "baseline"}),
        ("get", f"/api/v1/compare?ids={RUN_A},{RUN_B}", None),
    ],
)
def test_all_run_scoped_api_surfaces_accept_full_ids(
    api_client: TestClient,
    method: str,
    path: str,
    json_body: dict[str, str] | None,
) -> None:
    response = api_client.request(method, path, json=json_body)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/runs/%25",
        "/api/v1/runs/%25/metrics",
        "/api/v1/runs/%25/artifacts",
        "/api/v1/runs/%25/files",
        "/api/v1/runs/%25/logs/stdout",
        "/api/v1/runs/%25/notes",
        "/api/v1/runs/%25/tags",
        f"/api/v1/compare?ids=%25,{RUN_B}",
        f"/api/v1/compare?ids=%20aaaa,{RUN_B}",
    ],
)
def test_all_run_scoped_api_surfaces_map_invalid_consistently(
    api_client: TestClient,
    path: str,
) -> None:
    method = "post" if path.endswith(("/notes", "/tags")) else "get"
    payload = {"body": "note"} if path.endswith("/notes") else {"tag": "tag"}
    response = api_client.request(method, path, json=payload)
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_run_id"


def test_api_ambiguous_error_has_candidate_count(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/runs/aaaa")
    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "ambiguous_run_id",
            "message": "Run ID prefix matches multiple runs.",
            "candidate_count": 2,
        }
    }


@pytest.mark.parametrize(
    ("args", "expected_exit"),
    [
        (["show", "%"], 2),
        (["show", "dead"], 1),
        (["show", "aaaa"], 2),
        (["compare", "%", RUN_B], 2),
        (["note", "add", "%", "text"], 2),
        (["note", "list", "%"], 2),
        (["tag", "add", "%", "tag"], 2),
        (["tag", "list", "%"], 2),
        (["export", "%", "--output", "bundle.zip"], 2),
        (["replay", "%", "--dry-run"], 2),
    ],
)
def test_cli_error_mapping(
    seeded_project: Path,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    expected_exit: int,
) -> None:
    monkeypatch.chdir(seeded_project)
    result = CliRunner().invoke(app, args)
    assert result.exit_code == expected_exit, result.output
