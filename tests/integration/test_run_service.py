"""Integration tests for the run service."""
import json
import sys
from pathlib import Path

import pytest

from researchtrace.services.project_service import ProjectService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import RunRepository, MetricRepository, ProjectRepository


class TestRunService:
    """Test running experiments through the service layer."""

    @pytest.fixture
    def project(self, tmp_path):
        """Create a test project."""
        svc = ProjectService()
        return svc.init_project(root=tmp_path, name="test-project")

    def test_successful_run(self, project):
        """A successful command is captured with metadata."""
        # Create a simple test script
        script = project / "test_script.py"
        script.write_text("print('hello world')\nprint('RTRACE_METRIC {\"name\":\"score\",\"value\":0.95}')\n")

        from researchtrace.services.run_service import RunService
        svc = RunService(project)
        run_id = svc.execute_run(
            command=[sys.executable, str(script)],
            name="test-run",
        )

        assert run_id is not None

        # Verify run was recorded
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                repo = RunRepository(session)
                run = repo.get(run_id)
                assert run is not None
                assert run.status == "succeeded"
                assert run.exit_code == 0
                assert run.display_command is not None
                assert run.duration_ms is not None
                assert run.duration_ms >= 0

    def test_failed_run_is_recorded(self, project):
        """A failed command is recorded with non-zero exit code."""
        script = project / "fail.py"
        script.write_text("import sys; print('error!', file=sys.stderr); sys.exit(1)\n")

        from researchtrace.services.run_service import RunService
        svc = RunService(project)
        run_id = svc.execute_run(command=[sys.executable, str(script)])

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                repo = RunRepository(session)
                run = repo.get(run_id)
                assert run.status == "failed"
                assert run.exit_code == 1

    def test_metrics_are_extracted(self, project):
        """Explicit RTRACE_METRIC lines are extracted."""
        script = project / "metrics.py"
        script.write_text(
            'print(\'RTRACE_METRIC {"name":"accuracy","value":0.93,"step":1}\')\n'
            'print(\'RTRACE_METRIC {"name":"loss","value":0.231,"step":1}\')\n'
        )

        from researchtrace.services.run_service import RunService
        svc = RunService(project)
        run_id = svc.execute_run(command=[sys.executable, str(script)])

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                metric_repo = MetricRepository(session)
                metrics = metric_repo.get_for_run(run_id)
                names = {m.name for m in metrics}
                assert "accuracy" in names
                assert "loss" in names

    def test_file_changes_detected(self, project):
        """Files created during a run are detected."""
        script = project / "create_file.py"
        script.write_text(
            'from pathlib import Path\n'
            'Path("output").mkdir(exist_ok=True)\n'
            'Path("output/result.txt").write_text("done")\n'
        )

        from researchtrace.services.run_service import RunService
        svc = RunService(project)
        run_id = svc.execute_run(command=[sys.executable, str(script)])

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.storage.repositories import FileChangeRepository
                fc_repo = FileChangeRepository(session)
                changes = fc_repo.get_for_run(run_id)
                paths = {fc.relative_path for fc in changes}
                assert any("result.txt" in p for p in paths)
