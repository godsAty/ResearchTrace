"""Real RunService lifecycle transitions, failure retention, and repair."""

from __future__ import annotations

import sys
from pathlib import Path

from researchtrace.domain.models import Run, RunLog
from researchtrace.services.doctor_service import DoctorService
from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session


def test_failed_stream_retains_temp_and_doctor_recovers_it(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="lifecycle")
    script = project / "emit.py"
    script.write_text("print('recover-me')\n")
    service = RunService(project)
    original_store = service.object_store.store

    def fail_stdout(path: Path) -> str:
        if "_stdout_" in path.name:
            raise OSError("injected stdout store failure")
        return original_store(path)

    service.object_store.store = fail_stdout  # type: ignore[method-assign]
    run_id = service.execute_run([sys.executable, str(script)])
    db_path = project / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        stdout = (
            session.query(RunLog)
            .filter(RunLog.run_id == run_id, RunLog.stream == "stdout")
            .one()
        )
        assert stdout.state == "failed"
        assert stdout.finalized is False
        assert stdout.active_temp_path is not None
        retained_path = Path(stdout.active_temp_path)
        assert retained_path.exists()

    checks = DoctorService(project).run_checks(repair=True)
    assert any(
        check["name"] == "Run log recovery" and "Recovered 1 of 1" in check["message"]
        for check in checks
    )

    with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
        run = session.query(Run).filter(Run.id == run_id).one()
        stdout = (
            session.query(RunLog)
            .filter(RunLog.run_id == run_id, RunLog.stream == "stdout")
            .one()
        )
        assert stdout.state == "recovered"
        assert stdout.finalized is True
        assert stdout.active_temp_path is None
        assert stdout.artifact_id == run.stdout_artifact_id
    assert retained_path.exists() is False
