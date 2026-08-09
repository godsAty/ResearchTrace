"""Tests for Research CLI entity ID resolution and real journeys."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from researchtrace.domain.models import Run
from researchtrace.services.project_service import ProjectService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ProjectRepository


def _run_cli(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parents[2] / "src")
    return subprocess.run(
        [sys.executable, "-m", "researchtrace.cli.app", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture
def research_project(tmp_path: Path) -> tuple[Path, list[str]]:
    root = ProjectService().init_project(root=tmp_path, name="research-cli")
    run_ids = [
        "aaaaaaaa-1111-4111-8111-111111111111",
        "aaaaaaaa-2222-4222-8222-222222222222",
    ]
    db_path = root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        project = ProjectRepository(session).get()
        assert project is not None
        session.add_all([Run(id=run_id, project_id=project.id) for run_id in run_ids])
    return root, run_ids


class TestEntityResolver:
    """Test EntityResolver utility functions."""

    def test_normalize_identifier_strips_whitespace(self):
        from researchtrace.services.entity_resolver import normalize_identifier

        assert normalize_identifier("  abc  ") == "abc"

    def test_validate_uuid_format_valid(self):
        from researchtrace.services.entity_resolver import validate_uuid_format

        assert validate_uuid_format("12345678-1234-1234-1234-123456789012") is True

    def test_validate_uuid_format_invalid(self):
        from researchtrace.services.entity_resolver import validate_uuid_format

        assert validate_uuid_format("not-a-uuid") is False

    def test_to_canonical_uuid(self):
        from researchtrace.services.entity_resolver import to_canonical_uuid

        result = to_canonical_uuid("12345678123412341234123456789012")
        assert result == "12345678-1234-1234-1234-123456789012"

    def test_strip_hyphens(self):
        from researchtrace.services.entity_resolver import strip_hyphens

        assert strip_hyphens("1234-5678") == "12345678"


class TestFailureCLIJourney:
    def test_fresh_crud_without_run_preserves_fields(
        self, research_project: tuple[Path, list[str]]
    ) -> None:
        root, _ = research_project
        added = _run_cli(
            [
                "failure",
                "add",
                "convergence",
                "--title",
                "Diverged",
                "--symptom",
                "loss nan",
                "--cause",
                "high lr",
                "--attempt",
                "lower lr",
                "--result",
                "stable",
                "--retry-condition",
                "new data",
            ],
            root,
        )
        assert added.returncode == 0
        failure_prefix = re.search(r"([0-9a-f]{8})", added.stdout)
        assert failure_prefix is not None

        shown = _run_cli(["failure", "show", failure_prefix.group(1)], root)
        assert shown.returncode == 0
        data = json.loads(shown.stdout)
        assert data["title"] == "Diverged"
        assert data["symptom"] == "loss nan"
        assert data["attempt"] == "lower lr"
        assert data["run_id"] is None

        updated = _run_cli(
            [
                "failure",
                "update",
                data["id"].replace("-", ""),
                "--title",
                "Resolved",
                "--status",
                "resolved",
            ],
            root,
        )
        assert updated.returncode == 0
        shown = _run_cli(["failure", "show", data["id"]], root)
        assert json.loads(shown.stdout)["status"] == "resolved"
        assert _run_cli(["failure", "list"], root).returncode == 0
        assert _run_cli(["failure", "delete", data["id"]], root).returncode == 0

    @pytest.mark.parametrize("form_index", [0, 1, 2])
    def test_run_id_forms(
        self,
        research_project: tuple[Path, list[str]],
        form_index: int,
    ) -> None:
        root, run_ids = research_project
        forms = (run_ids[0], run_ids[0].replace("-", ""), "aaaaaaaa-1")
        result = _run_cli(
            ["failure", "add", "code", "--run", forms[form_index]],
            root,
        )
        assert result.returncode == 0
        assert "Traceback" not in result.stderr

    @pytest.mark.parametrize("run_id", ["deadbeef", "aaaa"])
    def test_missing_and_ambiguous_run_are_clean_errors(
        self,
        research_project: tuple[Path, list[str]],
        run_id: str,
    ) -> None:
        root, _ = research_project
        result = _run_cli(["failure", "add", "code", "--run", run_id], root)
        assert result.returncode != 0
        assert "Traceback" not in result.stderr


class TestDecisionUnlinkJourney:
    def test_cli_and_api_use_canonical_ids_and_idempotent_unlink(
        self, research_project: tuple[Path, list[str]]
    ) -> None:
        root, _ = research_project
        executed = _run_cli(
            ["run", "--", sys.executable, "-c", "print('decision evidence')"],
            root,
        )
        assert executed.returncode == 0
        run_id = json.loads(_run_cli(["list", "--json"], root).stdout)[0]["id"]
        added = _run_cli(["decision", "add", "Which model?", "Model A"], root)
        assert added.returncode == 0
        prefix_match = re.search(r"([0-9a-f]{8})", added.stdout)
        assert prefix_match is not None
        shown = _run_cli(["decision", "show", prefix_match.group(1)], root)
        decision = json.loads(shown.stdout)

        linked = _run_cli(
            [
                "decision",
                "link-evidence",
                decision["id"],
                run_id.replace("-", ""),
            ],
            root,
        )
        assert linked.returncode == 0
        assert "Traceback" not in linked.stderr
        shown = _run_cli(["decision", "show", decision["id"].replace("-", "")], root)
        assert json.loads(shown.stdout)["evidence"][0]["run_id"] == run_id

        unlinked = _run_cli(
            ["decision", "unlink-evidence", decision["id"][:8], run_id[:8]],
            root,
        )
        assert unlinked.returncode == 0
        assert "Traceback" not in unlinked.stderr
        assert (
            json.loads(_run_cli(["decision", "show", decision["id"]], root).stdout)["evidence"]
            == []
        )
        assert (
            _run_cli(["decision", "unlink-evidence", decision["id"], run_id], root).returncode == 0
        )
