"""Real Alembic migration coverage for failure_memory revision 003 and 004."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from researchtrace.services.project_service import ProjectService

MIGRATIONS = Path(__file__).parents[2] / "src" / "researchtrace" / "storage" / "migrations"
FAILURE_COLUMNS_003 = {
    "id",
    "run_id",
    "title",
    "failure_category",
    "symptom",
    "root_cause",
    "attempt",
    "result",
    "retry_condition",
    "status",
    "created_at",
    "updated_at",
}


def _config(db_path: Path) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return config


def _upgrade(db_path: Path, revision: str) -> None:
    command.upgrade(_config(db_path), revision)


def _downgrade(db_path: Path, revision: str) -> None:
    command.downgrade(_config(db_path), revision)


def _revision(db_path: Path) -> str:
    with sqlite3.connect(db_path) as connection:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    assert row is not None
    return str(row[0])


def _failure_columns(db_path: Path) -> set[str]:
    with sqlite3.connect(db_path) as connection:
        return {str(row[1]) for row in connection.execute("PRAGMA table_info(failure_memory)")}


def _insert_legacy_failure(db_path: Path, failure_id: str) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO failure_memory
                (id, run_id, failure_category, root_cause, attempted_fix,
                 result, retry_condition)
            VALUES (?, NULL, 'data', 'bad input', 'clean input',
                    'still failed', 'new dataset')
            """,
            (failure_id,),
        )


def test_fresh_init_reaches_003_with_complete_failure_schema(tmp_path: Path) -> None:
    root = ProjectService().init_project(root=tmp_path, name="fresh")
    db_path = root / ".researchtrace" / "researchtrace.db"

    assert _revision(db_path) == "005"
    assert _failure_columns(db_path) == FAILURE_COLUMNS_003


@pytest.mark.parametrize("source_revision", ["001", "002"])
def test_upgrade_from_legacy_revision_preserves_failure(
    tmp_path: Path, source_revision: str
) -> None:
    db_path = tmp_path / f"from-{source_revision}.db"
    _upgrade(db_path, source_revision)
    failure_id = "1" * 32
    _insert_legacy_failure(db_path, failure_id)

    _upgrade(db_path, "head")

    assert _revision(db_path) == "005"
    assert _failure_columns(db_path) == FAILURE_COLUMNS_003
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT failure_category, root_cause, attempt, result,
                   retry_condition, title, symptom, status, updated_at
            FROM failure_memory WHERE id = ?
            """,
            (failure_id,),
        ).fetchone()
    assert row == (
        "data",
        "bad input",
        "clean input",
        "still failed",
        "new dataset",
        None,
        None,
        "active",
        None,
    )


def test_downgrade_003_to_002_then_upgrade_preserves_legacy_fields(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "round-trip.db"
    _upgrade(db_path, "head")
    failure_id = "2" * 32
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO failure_memory
                (id, failure_category, root_cause, result, retry_condition,
                 title, symptom, attempt, status)
            VALUES (?, 'code', 'bug', 'failed', 'retry', 'new title',
                    'traceback', 'new attempt', 'resolved')
            """,
            (failure_id,),
        )

    _downgrade(db_path, "002")
    assert _revision(db_path) == "002"
    assert _failure_columns(db_path) == (
        FAILURE_COLUMNS_003 - {"title", "symptom", "attempt", "status", "updated_at"}
        | {"attempted_fix"}
    )

    _upgrade(db_path, "003")
    assert _revision(db_path) == "003"
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT failure_category, root_cause, attempt, result,
                   retry_condition, status
            FROM failure_memory WHERE id = ?
            """,
            (failure_id,),
        ).fetchone()
    assert row == ("code", "bug", "new attempt", "failed", "retry", "active")
