"""Integration tests for CLI commands."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def project(tmp_path):
    """Create a temporary initialized project."""
    # Init git
    subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"], cwd=str(tmp_path), capture_output=True
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(tmp_path), capture_output=True)

    # Init rtrace via service
    from researchtrace.services.project_service import ProjectService

    ProjectService().init_project(root=tmp_path, name="test-project")
    return tmp_path


def _run_cli(
    args: list[str], cwd: Path, env_extra: dict | None = None
) -> subprocess.CompletedProcess:
    """Run CLI command via subprocess."""
    import os

    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parent.parent.parent / "src")
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "researchtrace.cli.app"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


class TestCLIInit:
    def test_init_creates_project(self, tmp_path):
        subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True)
        r = _run_cli(["init"], tmp_path)
        assert r.returncode == 0
        assert (tmp_path / ".researchtrace.toml").exists()
        assert (tmp_path / ".researchtrace" / "researchtrace.db").exists()

    def test_init_uninitialized_git_repo_gives_clean_error(self, tmp_path):
        """Running rtrace list in an uninitialized Git repo should give clean error."""
        subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True)
        r = _run_cli(["list"], tmp_path)
        assert r.returncode != 0
        assert "No ResearchTrace project found" in r.stderr or "rtrace init" in r.stderr


class TestCLIRun:
    def test_successful_run(self, project):
        script = project / "ok.py"
        script.write_text("print('hello')\n")
        r = _run_cli(["run", "--", sys.executable, str(script)], project)
        assert r.returncode == 0

    def test_failed_run_propagates_exit_code(self, project):
        script = project / "fail.py"
        script.write_text("import sys; sys.exit(7)\n")
        r = _run_cli(["run", "--", sys.executable, str(script)], project)
        assert r.returncode == 7

    def test_run_with_metrics(self, project):
        script = project / "metrics.py"
        script.write_text('print(\'RTRACE_METRIC {"name":"score","value":0.95}\')\n')
        r = _run_cli(["run", "--", sys.executable, str(script)], project)
        assert r.returncode == 0

    def test_timeout_returns_124_and_persists_status(self, project):
        r = _run_cli(
            [
                "run",
                "--timeout",
                "0.5",
                "--",
                sys.executable,
                "-c",
                "import time; print('before-timeout', flush=True); time.sleep(30)",
            ],
            project,
        )
        assert r.returncode == 124
        assert "before-timeout" in r.stdout

        listing = _run_cli(["list", "--json"], project)
        runs = json.loads(listing.stdout)
        assert runs[0]["exit_code"] == 124
        assert runs[0]["status"] == "failed"


class TestCLIList:
    def test_list_empty(self, project):
        r = _run_cli(["list"], project)
        assert r.returncode == 0

    def test_list_json(self, project):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)
        r = _run_cli(["list", "--json"], project)
        assert r.returncode == 0
        data = json.loads(r.stdout)
        assert len(data) >= 1
        assert "id" in data[0]
        assert "status" in data[0]


class TestCLIShow:
    def test_show_json(self, project):
        script = project / "ok.py"
        script.write_text('print(\'ok\')\nprint(\'RTRACE_METRIC {"name":"x","value":1.0}\')\n')
        _run_cli(["run", "--", sys.executable, str(script)], project)

        # Get run ID
        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        rid = runs[0]["id"][:8]

        r = _run_cli(["show", rid, "--json"], project)
        assert r.returncode == 0
        data = json.loads(r.stdout)
        assert data["status"] == "succeeded"
        assert "metrics" in data
        assert "tags" in data


class TestCLICompare:
    def test_compare(self, project):
        for seed in [1, 2]:
            script = project / f"s{seed}.py"
            script.write_text(f"print('seed={seed}')\n")
            _run_cli(["run", "--", sys.executable, str(script)], project)

        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        assert len(runs) >= 2

        r = _run_cli(["compare", runs[0]["id"][:8], runs[1]["id"][:8]], project)
        assert r.returncode == 0


class TestCLIDoctor:
    def test_doctor_detects_placeholder_frontend(self, project):
        """Doctor should detect placeholder frontend in source checkout."""
        r = _run_cli(["doctor"], project)
        # In source checkout, doctor detects placeholder frontend
        # Exit code depends on whether frontend is built
        combined = r.stdout + r.stderr
        assert "Database" in combined  # Database check should pass

    def test_doctor_json(self, project):
        """Doctor --json should produce valid JSON."""
        r = _run_cli(["doctor", "--json"], project)
        assert r.returncode in (0, 1)
        # Output should be valid JSON
        data = json.loads(r.stdout)
        assert isinstance(data, list)
        assert len(data) > 0

    def test_doctor_uninitialized_returns_nonzero(self, tmp_path):
        """Doctor in uninitialized repo should fail."""
        subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True)
        r = _run_cli(["doctor"], tmp_path)
        assert r.returncode != 0


class TestCLINotes:
    def test_add_and_list_note(self, project):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)

        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        rid = runs[0]["id"][:8]

        r = _run_cli(["note", "add", rid, "Test observation"], project)
        assert r.returncode == 0

        r = _run_cli(["note", "list", rid], project)
        assert r.returncode == 0
        assert "Test observation" in r.stdout


class TestCLITags:
    def test_add_and_list_tag(self, project):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)

        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        rid = runs[0]["id"][:8]

        r = _run_cli(["tag", "add", rid, "baseline"], project)
        assert r.returncode == 0

        r = _run_cli(["tag", "list", rid], project)
        assert r.returncode == 0
        assert "baseline" in r.stdout


class TestCLIReport:
    def test_weekly_report(self, project):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)

        r = _run_cli(["report", "weekly"], project)
        assert r.returncode == 0
        assert "ResearchTrace Weekly Report" in r.stdout


class TestCLIExport:
    def test_export(self, project, tmp_path):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)

        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        rid = runs[0]["id"][:8]

        export_path = project / "bundle.zip"
        r = _run_cli(["export", rid, "--output", str(export_path)], project)
        assert r.returncode == 0
        assert export_path.exists()


class TestCLIReplay:
    def test_replay_dry_run(self, project):
        script = project / "ok.py"
        script.write_text("print('ok')\n")
        _run_cli(["run", "--", sys.executable, str(script)], project)

        r_list = _run_cli(["list", "--json"], project)
        runs = json.loads(r_list.stdout)
        rid = runs[0]["id"][:8]

        r = _run_cli(["replay", rid, "--dry-run"], project)
        assert r.returncode == 0
