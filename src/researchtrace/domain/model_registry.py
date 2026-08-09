"""Unified model registry ensuring all table metadata is consistent.

All modules that need the complete table set should import from here.
"""
from researchtrace.domain import models as _models
from researchtrace.domain import research as _research  # noqa: F401

Base = _models.Base

# The complete metadata containing ALL tables
METADATA = Base.metadata

# Expected table names for validation
EXPECTED_TABLES = sorted([
    "projects",
    "runs",
    "git_snapshots",
    "environment_snapshots",
    "metrics",
    "metric_series",
    "metric_points",
    "metric_evidence",
    "artifacts",
    "run_artifacts",
    "file_changes",
    "notes",
    "tags",
    "run_tags",
    "reports",
    "experiment_groups",
    "experiment_group_members",
    "research_decisions",
    "decision_evidence",
    "failure_memory",
    "run_logs",
])


def get_expected_tables() -> list[str]:
    """Return sorted list of all expected table names."""
    return list(EXPECTED_TABLES)


def validate_schema(engine) -> list[str]:
    """Validate that database has all expected tables.

    Returns list of issues (empty = valid).
    """
    from sqlalchemy import inspect as sa_inspect
    issues = []
    try:
        inspector = sa_inspect(engine)
        actual_tables = sorted(inspector.get_table_names())
        expected = set(EXPECTED_TABLES)
        actual = set(actual_tables)

        missing = expected - actual
        if missing:
            issues.append(f"Missing tables: {', '.join(sorted(missing))}")

        extra = actual - expected - {"alembic_version"}
        if extra:
            issues.append(f"Extra tables: {', '.join(sorted(extra))}")
    except Exception as e:
        issues.append(f"Schema validation failed: {e}")
    return issues
