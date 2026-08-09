"""Database setup and session management for ResearchTrace."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import create_engine, event, text
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

if TYPE_CHECKING:
    from collections.abc import Generator

    from sqlalchemy.engine import Engine

ROOT = Path(__file__).parent.parent.parent.parent
MIGRATIONS_DIR = Path(__file__).parent / "migrations"
CURRENT_SCHEMA_REVISION = "005"
SUPPORTED_SCHEMA_REVISIONS = frozenset({"001", "002", "003", "004", "005"})

_FAILURE_MEMORY_COLUMNS = {"title", "symptom", "attempt", "status", "updated_at"}
_ARTIFACT_PRIVACY_COLUMNS = {
    "format_status",
    "detected_format",
    "format_detector_version",
    "storage_decision",
    "export_decision",
    "scanned_at",
}
_RUN_LOG_COLUMNS = {
    "id",
    "run_id",
    "stream",
    "state",
    "active_temp_path",
    "object_checksum",
    "object_store_path",
    "artifact_id",
    "size_bytes",
    "line_count",
    "encoding",
    "created_at",
    "finalized_at",
    "finalized",
    "truncated",
    "recovery_status",
    "warning",
}
_RUN_LOG_DEFAULTS = {
    "state": "writing",
    "size_bytes": "0",
    "line_count": "0",
    "encoding": "utf-8",
    "finalized": "0",
    "truncated": "0",
}
_RESEARCH_UNIQUES = {
    "experiment_group_members": ("group_id", "run_id"),
    "decision_evidence": ("decision_id", "run_id", "evidence_type"),
}
_CRITICAL_FOREIGN_KEYS = {
    "experiment_group_members": {
        (("group_id",), "experiment_groups", ("id",)),
        (("run_id",), "runs", ("id",)),
    },
    "decision_evidence": {
        (("decision_id",), "research_decisions", ("id",)),
        (("run_id",), "runs", ("id",)),
    },
    "failure_memory": {(("run_id",), "runs", ("id",))},
    "run_logs": {
        (("run_id",), "runs", ("id",)),
        (("artifact_id",), "artifacts", ("id",)),
    },
}
_CRITICAL_INDEXES = {
    "runs": {("project_id",), ("status",)},
    "experiment_group_members": {("group_id",), ("run_id",)},
    "decision_evidence": {("decision_id",), ("run_id",)},
    "failure_memory": {("run_id",)},
    "run_logs": {("run_id",)},
}


def get_database_url(db_path: Path) -> str:
    """Get the SQLite database URL."""
    return f"sqlite:///{db_path.as_posix()}"


def create_engine_for_project(db_path: Path) -> Engine:
    """Create a SQLAlchemy engine configured for a ResearchTrace project."""
    url = get_database_url(db_path)
    engine = create_engine(
        url,
        echo=False,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", _set_sqlite_pragma)
    return engine


def _set_sqlite_pragma(dbapi_connection: object, connection_record: object) -> None:
    """Enable foreign keys and WAL mode for SQLite connections."""
    cursor = dbapi_connection.cursor()  # type: ignore[union-attr]
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def create_readonly_engine_for_project(db_path: Path) -> Engine:
    """Create an inspector engine that cannot mutate the SQLite file."""

    def connect_readonly() -> sqlite3.Connection:
        return sqlite3.connect(
            f"file:{db_path.as_posix()}?mode=ro",
            uri=True,
            check_same_thread=False,
        )

    return create_engine("sqlite://", creator=connect_readonly)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory for the given engine."""
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_database(db_path: Path) -> None:
    """Initialize database by running Alembic migrations.

    For fresh databases: runs upgrade head to create all tables.
    For existing databases: runs upgrade head to apply pending migrations.
    """
    from researchtrace.exceptions import SchemaIncompatibleError

    existing_tables: set[str] = set()
    if db_path.exists():
        engine = create_readonly_engine_for_project(db_path)
        try:
            existing_tables = set(sa_inspect(engine).get_table_names())
        finally:
            engine.dispose()

    if existing_tables:
        revision = get_database_revision(db_path)
        if revision not in SUPPORTED_SCHEMA_REVISIONS:
            raise SchemaIncompatibleError(
                [
                    "Alembic revision mismatch: "
                    f"expected one of {', '.join(sorted(SUPPORTED_SCHEMA_REVISIONS))}; "
                    f"got {revision or 'missing'}"
                ]
            )
        valid, issues = validate_schema_for_revision(db_path, revision)
        if not valid:
            raise SchemaIncompatibleError(issues)

    _alembic_upgrade(db_path)

    valid, issues = validate_schema_fully(db_path)
    if not valid:
        raise SchemaIncompatibleError(issues)


def _alembic_upgrade(db_path: Path) -> None:
    """Run Alembic upgrade using Python API."""
    try:
        from alembic import command as alembic_command
        from alembic.config import Config

        alembic_cfg = Config()
        alembic_cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
        alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")

        alembic_command.upgrade(alembic_cfg, "head")
    except Exception as e:
        # If Alembic fails, fall back to create_all but do NOT stamp
        raise RuntimeError(f"Alembic migration failed: {e}") from e


def _alembic_stamp(db_path: Path, revision: str) -> None:
    """Stamp database with a specific revision."""
    try:
        from alembic import command as alembic_command
        from alembic.config import Config

        alembic_cfg = Config()
        alembic_cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
        alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")

        alembic_command.stamp(alembic_cfg, revision)
    except Exception:
        import logging

        logging.getLogger(__name__).debug(
            "Alembic stamp failed (non-critical for legacy databases)", exc_info=True
        )


@contextmanager
def get_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Get a database session with automatic commit/rollback."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class ProjectDatabase:
    """Manages the lifecycle of a project's database connection."""

    def __init__(self, db_path: Path, *, validate_schema: bool = True) -> None:
        self.db_path = db_path
        self._validate_schema = validate_schema
        self._schema_validated = False
        self._engine: Engine | None = None
        self._session_factory: sessionmaker[Session] | None = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            if self._validate_schema and not self._schema_validated:
                from researchtrace.exceptions import SchemaIncompatibleError

                valid, issues = validate_schema_fully(self.db_path)
                if not valid:
                    raise SchemaIncompatibleError(issues)
                self._schema_validated = True
            self._engine = create_engine_for_project(self.db_path)
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        if self._session_factory is None:
            self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        return self._session_factory

    def get_session(self) -> Generator[Session, None, None]:
        """Get a session with automatic commit/rollback."""
        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        """Dispose of the engine and release all connections."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
            self._session_factory = None
            self._schema_validated = False

    def __enter__(self) -> ProjectDatabase:
        return self

    def __exit__(self, *args: object) -> None:
        self.dispose()


def run_migrations(db_path: Path) -> None:
    """Run Alembic migrations to bring the database to head."""
    import os
    import subprocess

    # Set the database URL for Alembic
    env = os.environ.copy()
    env["RESEARCHTRACE_DB_URL"] = f"sqlite:///{db_path.as_posix()}"

    # Run alembic upgrade head
    alembic_ini = Path(__file__).parent.parent.parent.parent / "alembic.ini"
    if alembic_ini.exists():
        try:
            result = subprocess.run(
                ["alembic", "-c", str(alembic_ini), "upgrade", "head"],
                cwd=str(alembic_ini.parent),
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            if result.returncode != 0:
                raise RuntimeError(f"Alembic migration failed: {result.stderr}")
        except FileNotFoundError:
            # Alembic not installed, fall back to create_all
            pass


def check_schema_compatible(db_path: Path) -> tuple[bool, list[str]]:
    """Backward-compatible alias for the complete, read-only validator."""
    return validate_schema_fully(db_path)


def validate_schema_fully(db_path: Path) -> tuple[bool, list[str]]:
    """Validate that the database schema matches the current ORM completely.

    Checks all tables, columns, and constraints from the Model Registry.
    Returns (is_compatible, list_of_issues).
    """
    return _validate_schema(
        db_path,
        expected_revision=CURRENT_SCHEMA_REVISION,
        require_failure_fields=True,
        require_research_uniques=True,
        require_artifact_privacy_fields=True,
        require_run_logs=True,
    )


def validate_schema_for_revision(db_path: Path, revision: str) -> tuple[bool, list[str]]:
    """Validate a known migration source without modifying it."""
    if revision not in SUPPORTED_SCHEMA_REVISIONS:
        return False, [f"Unsupported Alembic revision: {revision}"]
    return _validate_schema(
        db_path,
        expected_revision=revision,
        require_failure_fields=revision in {"003", "004", "005"},
        require_research_uniques=revision in {"002", "003", "004", "005"},
        require_artifact_privacy_fields=revision in {"004", "005"},
        require_run_logs=revision == "005",
    )


def get_database_revision(db_path: Path) -> str | None:
    """Read the current Alembic revision without running migrations."""
    if not db_path.exists():
        return None
    engine = create_readonly_engine_for_project(db_path)
    try:
        inspector = sa_inspect(engine)
        if "alembic_version" not in inspector.get_table_names():
            return None
        with engine.connect() as connection:
            return connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one_or_none()
    except SQLAlchemyError:
        return None
    finally:
        engine.dispose()


def _validate_schema(
    db_path: Path,
    *,
    expected_revision: str,
    require_failure_fields: bool,
    require_research_uniques: bool,
    require_artifact_privacy_fields: bool,
    require_run_logs: bool,
) -> tuple[bool, list[str]]:
    """Inspect revision, tables, critical columns, constraints, FKs and indexes."""
    from researchtrace.domain.model_registry import EXPECTED_TABLES

    issues: list[str] = []
    engine = create_readonly_engine_for_project(db_path)
    try:
        inspector = sa_inspect(engine)
        tables_with_version = set(inspector.get_table_names())
        actual_tables = tables_with_version - {"alembic_version"}
        expected_tables = set(EXPECTED_TABLES)
        if not require_run_logs:
            expected_tables.remove("run_logs")
        missing_tables = expected_tables - actual_tables
        if missing_tables:
            issues.append(f"Missing tables: {', '.join(sorted(missing_tables))}")

        revision = None
        if "alembic_version" in tables_with_version:
            with engine.connect() as connection:
                revision = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one_or_none()
        if revision != expected_revision:
            issues.append(
                "Alembic revision mismatch: "
                f"expected {expected_revision}; got {revision or 'missing'}"
            )

        if require_failure_fields and "failure_memory" in actual_tables:
            columns = {column["name"] for column in inspector.get_columns("failure_memory")}
            for missing in sorted(_FAILURE_MEMORY_COLUMNS - columns):
                issues.append(f"failure_memory missing column: {missing}")

        if require_artifact_privacy_fields and "artifacts" in actual_tables:
            columns = {column["name"] for column in inspector.get_columns("artifacts")}
            for missing in sorted(_ARTIFACT_PRIVACY_COLUMNS - columns):
                issues.append(f"artifacts missing column: {missing}")

        if require_run_logs and "run_logs" in actual_tables:
            run_log_columns = {
                str(column["name"]): column for column in inspector.get_columns("run_logs")
            }
            for missing in sorted(_RUN_LOG_COLUMNS - run_log_columns.keys()):
                issues.append(f"run_logs missing column: {missing}")
            for column_name, expected_default in _RUN_LOG_DEFAULTS.items():
                column = run_log_columns.get(column_name)
                if column is None:
                    continue
                actual_default = str(column.get("default") or "").strip("'\"()")
                if actual_default != expected_default:
                    issues.append(
                        f"run_logs invalid default for {column_name}: "
                        f"expected {expected_default}; got {actual_default or 'missing'}"
                    )

        if require_research_uniques:
            for table_name, columns in _RESEARCH_UNIQUES.items():
                if table_name not in actual_tables:
                    continue
                unique_sets = {
                    tuple(item.get("column_names") or ())
                    for item in inspector.get_unique_constraints(table_name)
                }
                if columns not in unique_sets:
                    issues.append(f"{table_name} missing unique constraint: ({', '.join(columns)})")

        for table_name, expected_fks in _CRITICAL_FOREIGN_KEYS.items():
            if table_name not in actual_tables:
                continue
            actual_fks = {
                (
                    tuple(item.get("constrained_columns") or ()),
                    str(item.get("referred_table")),
                    tuple(item.get("referred_columns") or ()),
                )
                for item in inspector.get_foreign_keys(table_name)
            }
            for columns, referred_table, referred_columns in sorted(expected_fks):
                if (columns, referred_table, referred_columns) not in actual_fks:
                    issues.append(
                        f"{table_name} missing foreign key: "
                        f"({', '.join(columns)}) -> {referred_table}({', '.join(referred_columns)})"
                    )

        for table_name, expected_indexes in _CRITICAL_INDEXES.items():
            if table_name not in actual_tables:
                continue
            actual_indexes = {
                tuple(item.get("column_names") or ()) for item in inspector.get_indexes(table_name)
            }
            for columns in sorted(expected_indexes):
                if columns not in actual_indexes:
                    issues.append(f"{table_name} missing index: ({', '.join(columns)})")
    except SQLAlchemyError as exc:
        issues.append(f"Schema validation failed: {exc}")
    finally:
        engine.dispose()

    return not issues, issues
