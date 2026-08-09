"""Fault-injection coverage for durable log finalization and recovery."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from researchtrace.domain.models import Run, RunLog
from researchtrace.services.doctor_service import DoctorService
from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ArtifactRepository, RunRepository


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return ProjectService().init_project(root=tmp_path, name="log-faults")


def _command(project: Path) -> list[str]:
    script = project / "emit.py"
    script.write_text(
        "import sys\n"
        "print('stdout-evidence', flush=True)\n"
        "print('stderr-evidence', file=sys.stderr, flush=True)\n"
    )
    return [sys.executable, str(script)]


def _log_snapshot(project: Path) -> tuple[Run, dict[str, RunLog]]:
    with ProjectDatabase(
        project / ".researchtrace" / "researchtrace.db"
    ) as db, get_session(db.session_factory) as session:
        run = session.query(Run).one()
        logs = {log.stream: log for log in session.query(RunLog).all()}
        session.expunge(run)
        for log in logs.values():
            session.expunge(log)
        return run, logs


@pytest.mark.parametrize("failed_stream", ["stdout", "stderr"])
def test_object_store_failure_is_isolated_per_stream(
    project: Path,
    failed_stream: str,
) -> None:
    service = RunService(project)
    original_store = service.object_store.store

    def fail_one_stream(path: Path) -> str:
        if f"_{failed_stream}_" in path.name:
            raise OSError(f"injected {failed_stream} failure")
        return original_store(path)

    service.object_store.store = fail_one_stream  # type: ignore[method-assign]
    run_id = service.execute_run(_command(project))
    run, logs = _log_snapshot(project)

    assert run.id == run_id
    assert logs[failed_stream].state == "failed"
    assert logs[failed_stream].finalized is False
    assert logs[failed_stream].warning is not None
    assert logs[failed_stream].active_temp_path is not None
    assert Path(logs[failed_stream].active_temp_path).exists()

    successful_stream = "stderr" if failed_stream == "stdout" else "stdout"
    assert logs[successful_stream].state == "finalized"
    assert logs[successful_stream].finalized is True
    assert logs[successful_stream].artifact_id is not None
    assert logs[successful_stream].active_temp_path is None


def test_artifact_insert_failure_keeps_objects_and_both_temp_files(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_create = ArtifactRepository.create

    def fail_log_artifact(self: ArtifactRepository, **kwargs: object):
        if kwargs.get("original_relative_path") == "<stdout>":
            raise RuntimeError("injected Artifact insert failure")
        return original_create(self, **kwargs)

    monkeypatch.setattr(ArtifactRepository, "create", fail_log_artifact)
    service = RunService(project)
    with pytest.raises(RuntimeError, match="Artifact insert"):
        service.execute_run(_command(project))

    run, logs = _log_snapshot(project)
    assert run.status == "abandoned"
    assert {log.state for log in logs.values()} == {"finalizing"}
    for log in logs.values():
        assert log.object_checksum is not None
        assert service.object_store.exists(log.object_checksum)
        assert log.active_temp_path is not None
        assert Path(log.active_temp_path).exists()


def test_runlog_update_failure_keeps_recovery_evidence(project: Path) -> None:
    def fail_finalized_runlog(_session: Session, _flush_context: object, _instances: object) -> None:
        if any(
            isinstance(item, RunLog) and item.state == "finalized"
            for item in _session.dirty
        ):
            raise RuntimeError("injected RunLog update failure")

    event.listen(Session, "before_flush", fail_finalized_runlog)
    service = RunService(project)
    try:
        with pytest.raises(RuntimeError, match="RunLog update"):
            service.execute_run(_command(project))
    finally:
        event.remove(Session, "before_flush", fail_finalized_runlog)

    run, logs = _log_snapshot(project)
    assert run.status == "abandoned"
    assert {log.state for log in logs.values()} == {"finalizing"}
    assert service.object_store.object_count() >= 2
    assert all(
        log.active_temp_path and Path(log.active_temp_path).exists()
        for log in logs.values()
    )


def test_run_finalize_failure_is_reported_and_doctor_recovers(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_finalize(self: RunRepository, *args: object, **kwargs: object) -> None:
        raise RuntimeError("injected Run finalize failure")

    monkeypatch.setattr(RunRepository, "finalize", fail_finalize)
    with pytest.raises(RuntimeError, match="Run finalize"):
        RunService(project).execute_run(_command(project))

    run, before = _log_snapshot(project)
    assert run.status == "abandoned"
    assert {log.state for log in before.values()} == {"finalizing"}
    temp_paths = [Path(log.active_temp_path) for log in before.values() if log.active_temp_path]
    assert len(temp_paths) == 2
    assert all(path.exists() for path in temp_paths)

    report_only = DoctorService(project).run_checks(repair=False)
    assert any(
        check["name"] == "Run log recovery" and check["status"] == "warning"
        for check in report_only
    )
    assert all(path.exists() for path in temp_paths)

    repaired = DoctorService(project).run_checks(repair=True)
    assert any(
        check["name"] == "Run log recovery" and "Recovered 2 of 2" in check["message"]
        for check in repaired
    )
    recovered_run, recovered = _log_snapshot(project)
    assert {log.state for log in recovered.values()} == {"recovered"}
    assert all(log.finalized for log in recovered.values())
    assert all(log.active_temp_path is None for log in recovered.values())
    assert recovered_run.stdout_artifact_id is not None
    assert recovered_run.stderr_artifact_id is not None
    assert all(path.exists() is False for path in temp_paths)
