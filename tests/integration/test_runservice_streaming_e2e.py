"""Real product E2E tests for RunService with streaming logs."""
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ArtifactRepository, RunRepository


@pytest.fixture
def project(tmp_path):
    """Create a real initialized project."""
    svc = ProjectService()
    return svc.init_project(root=tmp_path, name="e2e-test")


@pytest.fixture
def run_service(project):
    """Create RunService for project."""
    return RunService(project)


class TestRunServiceStreamingE2E:
    """Real E2E tests for RunService with streaming."""

    def test_basic_run_with_logs(self, run_service, project):
        """Basic run should produce stdout/stderr logs."""
        test_script = project / "test.py"
        test_script.write_text("print('hello')\nimport sys\nprint('error', file=sys.stderr)\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        # Verify run exists
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                assert run is not None
                assert run.status == "succeeded"

                # Verify artifacts exist
                art_repo = ArtifactRepository(session)
                assert run.stdout_artifact_id is not None
                assert run.stderr_artifact_id is not None

                stdout_art = art_repo.get(run.stdout_artifact_id)
                assert stdout_art is not None
                assert stdout_art.checksum is not None

    def test_large_output_run(self, run_service, project):
        """Run with large output should succeed."""
        test_script = project / "large_output.py"
        test_script.write_text("import sys\nfor i in range(1000):\n    print(f'line {i}')\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                assert run is not None
                assert run.status == "succeeded"

    def test_failed_run_preserves_logs(self, run_service, project):
        """Failed run should still preserve logs."""
        test_script = project / "fail.py"
        test_script.write_text("import sys\nprint('before fail')\nsys.exit(1)\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                assert run is not None
                assert run.status == "failed"
                assert run.exit_code == 1

                # Logs should still be preserved
                assert run.stdout_artifact_id is not None

    def test_runlog_records_created(self, run_service, project):
        """RunLog records should be created and finalized."""
        from researchtrace.domain.models import RunLog

        test_script = project / "test.py"
        test_script.write_text("print('test')\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                runlogs = session.query(RunLog).filter(RunLog.run_id == run_id).all()
                assert len(runlogs) == 2  # stdout and stderr

                for rl in runlogs:
                    assert rl.state == "finalized"
                    assert rl.finalized is True
                    assert rl.line_count >= 0

    def test_writing_runlogs_persist_active_temp_paths_during_real_run(
        self, run_service, project
    ):
        """A running process exposes both project-local temp files in the database."""
        from researchtrace.domain.models import RunLog

        release_path = project / "release-run"
        script = project / "wait_for_release.py"
        script.write_text(
            "import pathlib,sys,time\n"
            "release = pathlib.Path(sys.argv[1])\n"
            "print('live-stdout', flush=True)\n"
            "print('live-stderr', file=sys.stderr, flush=True)\n"
            "while not release.exists(): time.sleep(0.05)\n"
        )
        outcome: dict[str, object] = {}

        def execute() -> None:
            try:
                outcome["run_id"] = run_service.execute_run(
                    command=[sys.executable, str(script), str(release_path)]
                )
            except BaseException as exc:
                outcome["error"] = exc

        worker = threading.Thread(target=execute)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            observed: list[RunLog] = []
            while time.monotonic() < deadline:
                with ProjectDatabase(project / ".researchtrace" / "researchtrace.db") as db:
                    with get_session(db.session_factory) as session:
                        observed = session.query(RunLog).all()
                        if len(observed) == 2 and all(
                            log.state == "writing"
                            and log.active_temp_path
                            and Path(log.active_temp_path).exists()
                            for log in observed
                        ):
                            break
                time.sleep(0.05)
            assert len(observed) == 2
            assert {log.stream for log in observed} == {"stdout", "stderr"}
            for log in observed:
                assert log.state == "writing"
                assert log.active_temp_path is not None
                active_path = Path(log.active_temp_path)
                assert active_path.exists()
                assert active_path.parent == project / ".researchtrace" / "tmp" / "logs"
                assert active_path.name.startswith(f"{log.run_id}_{log.stream}_")
        finally:
            release_path.touch()
            worker.join(timeout=20)

        assert worker.is_alive() is False
        assert "error" not in outcome

    def test_scanner_index_with_project_root(self, run_service, project):
        """Scanner index should have project_root set."""
        test_script = project / "test.py"
        test_script.write_text("print('test')\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        index_path = project / ".researchtrace" / "scanner-index.json"
        assert index_path.exists()

        import json
        with open(index_path) as f:
            data = json.load(f)
        assert data["project_root"] is not None
        assert data["project_root"] != "."
        assert data["schema_version"] == 2

    def test_runservice_detects_same_size_mtime_content_change(
        self, run_service, project
    ):
        """The real command path uses identity plus content, never size:mtime."""
        from researchtrace.domain.models import FileChange

        payload = project / "payload.txt"
        payload.write_text("aaaa")
        script = project / "rewrite_same_metadata.py"
        script.write_text(
            "import os,pathlib,sys\n"
            "path = pathlib.Path(sys.argv[1])\n"
            "stat = path.stat()\n"
            "path.write_text('bbbb')\n"
            "os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))\n"
        )

        run_id = run_service.execute_run(
            command=[sys.executable, str(script), str(payload)]
        )

        with ProjectDatabase(
            project / ".researchtrace" / "researchtrace.db"
        ) as db, get_session(db.session_factory) as session:
            changes = (
                session.query(FileChange)
                .filter(
                    FileChange.run_id == run_id,
                    FileChange.relative_path == "payload.txt",
                )
                .all()
            )
            assert len(changes) == 1
            assert changes[0].change_type == "modified"

        import json

        index = json.loads(
            (project / ".researchtrace" / "scanner-index.json").read_text()
        )
        entry = next(
            item for item in index["entries"] if item["relative_path"] == "payload.txt"
        )
        assert entry["identity_method"] in {"windows_file_id", "posix_dev_ino"}
        assert entry["identity_stability"] == "high"
        assert not entry["file_identity"].startswith(f"{entry['size']}:")

    def test_temp_logs_cleaned_after_run(self, run_service, project):
        """Temp logs should be cleaned after successful run."""
        test_script = project / "test.py"
        test_script.write_text("print('test')\n")

        run_id = run_service.execute_run(
            command=[sys.executable, str(test_script)],
        )

        tmp_dir = project / ".researchtrace" / "tmp" / "logs"
        if tmp_dir.exists():
            tmp_files = list(tmp_dir.glob("*.log"))
            # Temp files should be cleaned up after successful run
            assert len(tmp_files) == 0

    def test_consecutive_runs(self, run_service, project):
        """Multiple consecutive runs should succeed."""
        test_script = project / "test.py"
        test_script.write_text("print('test')\n")

        run_id1 = run_service.execute_run(command=[sys.executable, str(test_script)])
        run_id2 = run_service.execute_run(command=[sys.executable, str(test_script)])

        assert run_id1 != run_id2

        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run1 = run_repo.get(run_id1)
                run2 = run_repo.get(run_id2)
                assert run1.status == "succeeded"
                assert run2.status == "succeeded"
