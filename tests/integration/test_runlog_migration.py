"""Real migration and schema-truth coverage for RunLog revision 005."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from researchtrace.domain.model_registry import EXPECTED_TABLES
from researchtrace.storage.database import (
    validate_schema_for_revision,
    validate_schema_fully,
)

MIGRATIONS = Path(__file__).parents[2] / "src" / "researchtrace" / "storage" / "migrations"
Corruptor = Callable[[Path], None]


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


def _sha256(db_path: Path) -> str:
    return hashlib.sha256(db_path.read_bytes()).hexdigest()


def _drop_run_logs(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("DROP TABLE run_logs")


def _drop_active_temp_path(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("ALTER TABLE run_logs DROP COLUMN active_temp_path")


def _drop_run_id_index(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("DROP INDEX ix_run_logs_run_id")


def _drop_run_id_foreign_key(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("ALTER TABLE run_logs RENAME TO run_logs_with_fk")
        connection.execute("CREATE TABLE run_logs AS SELECT * FROM run_logs_with_fk")
        connection.execute("DROP TABLE run_logs_with_fk")
        connection.execute("CREATE INDEX ix_run_logs_run_id ON run_logs (run_id)")


def _change_revision(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '999'")


def test_model_registry_and_fresh_migration_include_run_logs(tmp_path: Path) -> None:
    db_path = tmp_path / "fresh.db"
    _upgrade(db_path, "head")

    assert "run_logs" in EXPECTED_TABLES
    assert _revision(db_path) == "005"
    assert validate_schema_fully(db_path) == (True, [])


def test_upgrade_004_to_005_creates_valid_run_logs(tmp_path: Path) -> None:
    db_path = tmp_path / "from-004.db"
    _upgrade(db_path, "004")
    assert validate_schema_for_revision(db_path, "004") == (True, [])

    _upgrade(db_path, "005")

    assert _revision(db_path) == "005"
    assert validate_schema_fully(db_path) == (True, [])


def test_downgrade_005_to_004_then_upgrade_005(tmp_path: Path) -> None:
    db_path = tmp_path / "round-trip.db"
    _upgrade(db_path, "head")

    _downgrade(db_path, "004")
    assert validate_schema_for_revision(db_path, "004") == (True, [])

    _upgrade(db_path, "005")
    assert validate_schema_fully(db_path) == (True, [])


@pytest.mark.parametrize("revision", ["001", "002", "003", "004", "005"])
def test_each_real_migration_revision_validates_its_source_schema(
    tmp_path: Path,
    revision: str,
) -> None:
    db_path = tmp_path / f"revision-{revision}.db"
    _upgrade(db_path, revision)

    assert validate_schema_for_revision(db_path, revision) == (True, [])


@pytest.mark.parametrize(
    ("corrupt", "expected_issue"),
    [
        (_drop_run_logs, "Missing tables: run_logs"),
        (_drop_active_temp_path, "run_logs missing column: active_temp_path"),
        (_drop_run_id_foreign_key, "run_logs missing foreign key: (run_id) -> runs(id)"),
        (_drop_run_id_index, "run_logs missing index: (run_id)"),
        (_change_revision, "Alembic revision mismatch"),
    ],
)
def test_runlog_corruption_is_rejected_read_only(
    tmp_path: Path,
    corrupt: Corruptor,
    expected_issue: str,
) -> None:
    db_path = tmp_path / "corrupt.db"
    _upgrade(db_path, "head")
    corrupt(db_path)
    baseline_sha = _sha256(db_path)

    valid, issues = validate_schema_fully(db_path)

    assert valid is False
    assert any(expected_issue in issue for issue in issues)
    assert _sha256(db_path) == baseline_sha
