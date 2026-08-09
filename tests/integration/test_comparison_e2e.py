"""Integration E2E tests for ComparisonService.

Tests real comparison scenarios using actual database and services.
"""
import json
import sys
import os

import pytest

# Ensure src is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from researchtrace.services.comparison_service import ComparisonService
from researchtrace.services.metric_selection import select_final_point
from researchtrace.storage.database import ProjectDatabase, get_session, init_database
from researchtrace.storage.repositories import (
    ProjectRepository, RunRepository, MetricSeriesRepository,
    MetricPointRepository, MetricEvidenceRepo,
)
from researchtrace.domain.models import generate_id
from researchtrace.services.comparison_dto import SCHEMA_VERSION


@pytest.fixture
def db_session(tmp_path):
    """Create a real database session."""
    db_path = tmp_path / ".researchtrace" / "researchtrace.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    init_database(db_path)
    db = ProjectDatabase(db_path)
    with get_session(db.session_factory) as session:
        proj_repo = ProjectRepository(session)
        project = proj_repo.get_or_create("test-project", str(tmp_path))
        yield session, project
    db.dispose()


def _make_run(session, project, name="test", command="python train.py", status="succeeded"):
    """Helper to create a run."""
    repo = RunRepository(session)
    run = repo.create(
        project_id=project.id,
        command=[command],
        display_command=command,
        cwd="/tmp",
        name=name,
    )
    run.status = status
    return run


def _add_metric_series(session, run, name, points_data, unit=None, direction=None, value_type="numeric"):
    """Helper to add a metric series with points."""
    series_repo = MetricSeriesRepository(session)
    point_repo = MetricPointRepository(session)
    evidence_repo = MetricEvidenceRepo(session)

    series = series_repo.create(
        run_id=run.id,
        name=name,
        unit=unit,
        direction=direction,
        value_type=value_type,
    )
    for i, pd in enumerate(points_data):
        point = point_repo.create(
            series_id=series.id,
            step=pd.get("step"),
            epoch=pd.get("epoch"),
            numeric_value=pd.get("value"),
            text_value=pd.get("text"),
            sequence=i,
        )
        evidence_repo.create(
            point_id=point.id,
            source_type=pd.get("source", "explicit_protocol"),
            confidence=1.0,
        )
    return series


class TestComparisonE2E:
    """E2E tests for the Comparison service."""

    def test_same_runs_return_all_same(self, db_session):
        """Two identical runs should have all diffs as 'same'."""
        session, project = db_session
        run1 = _make_run(session, project, "run1")
        run2 = _make_run(session, project, "run2")
        _add_metric_series(session, run1, "loss", [{"step": 1, "value": 1.0}, {"step": 2, "value": 0.5}])
        _add_metric_series(session, run2, "loss", [{"step": 1, "value": 1.0}, {"step": 2, "value": 0.5}])
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])

        assert result.schema_version == SCHEMA_VERSION
        assert result.command_diff.status == "same"
        assert result.resource_diff.status == "same"
        assert len(result.scalar_metric_diff) > 0
        assert result.scalar_metric_diff[0].status == "same"

    def test_different_commands(self, db_session):
        """Different commands should show 'changed'."""
        session, project = db_session
        run1 = _make_run(session, project, "run1", command="python train.py --lr 0.01")
        run2 = _make_run(session, project, "run2", command="python train.py --lr 0.1")
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])
        assert result.command_diff.status == "changed"

    def test_scalar_metric_delta(self, db_session):
        """Different final values should compute correct delta."""
        session, project = db_session
        run1 = _make_run(session, project, "run1")
        run2 = _make_run(session, project, "run2")
        _add_metric_series(session, run1, "loss", [{"step": 1, "value": 1.0}, {"step": 2, "value": 0.5}])
        _add_metric_series(session, run2, "loss", [{"step": 1, "value": 0.8}, {"step": 2, "value": 0.3}])
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])

        assert len(result.scalar_metric_diff) >= 1
        loss_diff = next(d for d in result.scalar_metric_diff if "loss" in d.key)
        assert loss_diff.status == "changed"
        assert loss_diff.delta is not None
        assert abs(loss_diff.delta - 0.2) < 0.01

    def test_series_alignment_with_left_only(self, db_session):
        """Points only in left run should appear in left_only_points."""
        session, project = db_session
        run1 = _make_run(session, project, "run1")
        run2 = _make_run(session, project, "run2")
        _add_metric_series(session, run1, "loss", [
            {"step": 1, "value": 1.0}, {"step": 2, "value": 0.5}, {"step": 3, "value": 0.3}
        ])
        _add_metric_series(session, run2, "loss", [
            {"step": 1, "value": 0.9}, {"step": 2, "value": 0.4}
        ])
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])

        series = result.series_diff
        assert len(series) >= 1
        loss_series = next(s for s in series if "loss" in s.key)
        assert len(loss_series.left_only_points) >= 1
        assert loss_series.left_only_points[0].get("step") == 3

    def test_no_step_does_not_override_curve_final(self, db_session):
        """No-step observation should not override stepped final value."""
        session, project = db_session
        run1 = _make_run(session, project, "run1")
        _add_metric_series(session, run1, "score", [
            {"step": 1, "value": 1.0},
            {"step": 2, "value": 0.5},
            {"step": None, "value": 99.0},  # no-step observation
        ])
        run2 = _make_run(session, project, "run2")
        _add_metric_series(session, run2, "score", [
            {"step": 1, "value": 0.9},
            {"step": 2, "value": 0.4},
        ])
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])

        scalar = next(d for d in result.scalar_metric_diff if "score" in d.key)
        # Should select step=2 value (0.5), not no-step (99.0)
        assert scalar.left_value == 0.5

    def test_same_unit_different_direction_not_collapsed(self, db_session):
        """Same name but different direction should be separate series."""
        session, project = db_session
        run1 = _make_run(session, project, "run1")
        _add_metric_series(session, run1, "metric", [{"step": 1, "value": 1.0}], unit="x", direction="min")
        run2 = _make_run(session, project, "run2")
        _add_metric_series(session, run2, "metric", [{"step": 1, "value": 2.0}], unit="x", direction="max")
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])

        # Should have 2 different series, not 1 collapsed
        assert len(result.series_diff) == 2

    def test_schema_version_present(self, db_session):
        """ComparisonResponse must include schema_version."""
        session, project = db_session
        run1 = _make_run(session, project)
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1])
        assert result.schema_version == SCHEMA_VERSION

    def test_empty_runs_returns_empty_diffs(self, db_session):
        """Runs with no metrics should have empty diffs."""
        session, project = db_session
        run1 = _make_run(session, project)
        run2 = _make_run(session, project)
        session.commit()

        svc = ComparisonService(session)
        result = svc.compare([run1, run2])
        assert len(result.scalar_metric_diff) == 0
        assert len(result.series_diff) == 0
        assert len(result.warnings) > 0
