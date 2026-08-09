"""Schema corruption must be rejected before any project mutation."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from researchtrace.api.app import create_app
from researchtrace.exceptions import SchemaIncompatibleError
from researchtrace.services.project_service import ProjectService

Corruptor = Callable[[Path], None]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _project_rows(db_path: Path) -> list[tuple[object, ...]]:
    with sqlite3.connect(db_path) as connection:
        return connection.execute(
            "SELECT id, name, root_path, schema_version FROM projects ORDER BY id"
        ).fetchall()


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


def _drop_experiment_groups(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("DROP TABLE experiment_groups")


def _drop_failure_title(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("ALTER TABLE failure_memory DROP COLUMN title")


def _drop_research_unique(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute(
            "ALTER TABLE experiment_group_members RENAME TO experiment_group_members_old"
        )
        connection.execute(
            """
            CREATE TABLE experiment_group_members (
                id CHAR(32) NOT NULL PRIMARY KEY,
                group_id CHAR(32) NOT NULL REFERENCES experiment_groups(id),
                run_id CHAR(32) NOT NULL REFERENCES runs(id),
                role VARCHAR(50),
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            INSERT INTO experiment_group_members
                (id, group_id, run_id, role, added_at)
            SELECT id, group_id, run_id, role, added_at
            FROM experiment_group_members_old
            """
        )
        connection.execute("DROP TABLE experiment_group_members_old")
        connection.execute(
            "CREATE INDEX ix_experiment_group_members_group_id "
            "ON experiment_group_members (group_id)"
        )
        connection.execute(
            "CREATE INDEX ix_experiment_group_members_run_id ON experiment_group_members (run_id)"
        )


def _change_revision(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '999'")


def _checkpoint_corruption(db_path: Path) -> None:
    """Make the corruption baseline a stable main-file image, not pending WAL."""
    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


@pytest.mark.parametrize(
    ("scenario", "corrupt"),
    [
        ("missing_table", _drop_experiment_groups),
        ("missing_failure_column", _drop_failure_title),
        ("missing_research_unique", _drop_research_unique),
        ("revision_mismatch", _change_revision),
    ],
)
def test_corruption_is_rejected_without_any_mutation(
    tmp_path: Path,
    scenario: str,
    corrupt: Corruptor,
) -> None:
    root = ProjectService().init_project(root=tmp_path, name="Original")
    db_path = root / ".researchtrace" / "researchtrace.db"
    config_path = root / ".researchtrace.toml"
    corrupt(db_path)
    _checkpoint_corruption(db_path)

    baseline_db_sha = _sha256(db_path)
    baseline_config_sha = _sha256(config_path)
    baseline_projects = _project_rows(db_path)

    init_result = _run_cli(["init", "--name", "Mutated", str(root)], root)
    assert init_result.returncode != 0, scenario
    assert "schema_incompatible" in init_result.stderr
    assert "Traceback" not in init_result.stderr
    assert _sha256(db_path) == baseline_db_sha
    assert _sha256(config_path) == baseline_config_sha
    assert _project_rows(db_path) == baseline_projects

    cli_result = _run_cli(["list"], root)
    assert cli_result.returncode != 0, scenario
    assert "schema_incompatible" in cli_result.stderr
    assert "Traceback" not in cli_result.stderr
    assert _sha256(db_path) == baseline_db_sha
    assert _sha256(config_path) == baseline_config_sha
    assert _project_rows(db_path) == baseline_projects

    with (
        pytest.raises(SchemaIncompatibleError, match="schema_incompatible"),
        TestClient(create_app(root)),
    ):
        pass
    assert _sha256(db_path) == baseline_db_sha
    assert _sha256(config_path) == baseline_config_sha
    assert _project_rows(db_path) == baseline_projects
