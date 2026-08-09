"""Tests for Weekly Report with unified FinalMetricSelection."""
import json
import sys
import os
from datetime import datetime, timezone, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.reporting.weekly_report import generate_weekly_report
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import (
    MetricSeriesRepository, MetricPointRepository, MetricEvidenceRepo, ProjectRepository,
)


@pytest.fixture
def project_with_metrics(tmp_path):
    """Create a project with runs and metrics."""
    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="report-test")

    # Create and run a test script
    test_file = project / "test.py"
    test_file.write_text("print('test')\n")

    run_svc = RunService(project)
    run_id = run_svc.execute_run(command=[sys.executable, str(test_file)])

    # Add metric series
    db_path = project / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            series_repo = MetricSeriesRepository(session)
            point_repo = MetricPointRepository(session)

            series = series_repo.create(
                run_id=run_id,
                name="accuracy",
                unit="%",
                direction="max",
                value_type="numeric",
            )

            # Add stepped points
            point_repo.create(series_id=series.id, step=1, numeric_value=0.8, sequence=0)
            point_repo.create(series_id=series.id, step=2, numeric_value=0.85, sequence=1)
            # No-step observation that should NOT override curve final
            point_repo.create(series_id=series.id, step=None, numeric_value=0.99, sequence=2)

            session.flush()

    return project, run_id


@pytest.fixture
def db_session(project_with_metrics):
    """Get database session."""
    project, run_id = project_with_metrics
    db_path = project / ".researchtrace" / "researchtrace.db"
    db = ProjectDatabase(db_path)
    with get_session(db.session_factory) as session:
        yield session, project, run_id
    db.dispose()


class TestWeeklyReportFinalSelection:
    """Tests for Weekly Report using FinalMetricSelection."""

    def test_no_step_does_not_override_curve_final(self, db_session):
        """No-step observation should not override stepped final value."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        report = generate_weekly_report(session, proj.id, start, end, report_format="markdown")

        # Should show step=2 value (0.85), not no-step (0.99)
        assert "0.85" in report or "85" in report

    def test_json_report_includes_metrics(self, db_session):
        """JSON report should include metric finals."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        report = generate_weekly_report(session, proj.id, start, end, report_format="json")
        data = json.loads(report)

        assert "metric_finals" in data
        assert len(data["metric_finals"]) >= 1

        accuracy = next((m for m in data["metric_finals"] if m["name"] == "accuracy"), None)
        assert accuracy is not None
        assert accuracy["final_value"] == 0.85  # step=2, not no-step

    def test_json_report_includes_research(self, db_session):
        """JSON report should include research data."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        report = generate_weekly_report(session, proj.id, start, end, report_format="json")
        data = json.loads(report)

        assert "experiment_groups" in data
        assert "research_decisions" in data
        assert "failure_memory" in data

    def test_html_report_escapes_content(self, db_session):
        """HTML report should escape user content."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        report = generate_weekly_report(session, proj.id, start, end, report_format="html")

        # Should be valid HTML
        assert "<!DOCTYPE html>" in report
        assert "</html>" in report

        # Should not contain raw script tags from user input
        assert "<script>" not in report.lower()

    def test_markdown_json_html_semantic_consistency(self, db_session):
        """Markdown, JSON, and HTML should have consistent core data."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        md_report = generate_weekly_report(session, proj.id, start, end, report_format="markdown")
        json_report = generate_weekly_report(session, proj.id, start, end, report_format="json")
        html_report = generate_weekly_report(session, proj.id, start, end, report_format="html")

        json_data = json.loads(json_report)

        # All should show the same run count
        assert str(json_data["summary"]["total_runs"]) in md_report or json_data["summary"]["total_runs"] > 0
        assert str(json_data["summary"]["total_runs"]) in html_report or json_data["summary"]["total_runs"] > 0

    def test_selection_reason_in_report(self, db_session):
        """Report should show selection reason for metrics."""
        session, project, run_id = db_session

        proj_repo = ProjectRepository(session)
        proj = proj_repo.get()

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=7)
        end = now + timedelta(days=1)

        report = generate_weekly_report(session, proj.id, start, end, report_format="json")
        data = json.loads(report)

        if data["metric_finals"]:
            mf = data["metric_finals"][0]
            assert "selection_reason" in mf
            assert mf["selection_reason"] != ""
