"""Real CLI subprocess coverage through ProcessRunner and persisted Run state."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from researchtrace.services.project_service import ProjectService


def _cli(project: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parents[2] / "src")
    return subprocess.run(
        [sys.executable, "-m", "researchtrace.cli.app", *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_cli_success_and_nonzero_runs_exit_and_persist(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="cli-processrunner")

    success = _cli(
        project,
        ["run", "--", sys.executable, "-c", "print('cli-success')"],
    )
    failure = _cli(
        project,
        ["run", "--", sys.executable, "-c", "import sys;sys.exit(7)"],
    )
    listing = _cli(project, ["list", "--json"])

    assert success.returncode == 0
    assert "cli-success" in success.stdout
    assert failure.returncode == 7
    assert listing.returncode == 0
    runs = json.loads(listing.stdout)
    assert {run["exit_code"] for run in runs[:2]} == {0, 7}


def test_cli_timeout_exits_124_and_preserves_pre_timeout_output(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="cli-timeout")

    result = _cli(
        project,
        [
            "run",
            "--timeout",
            "0.3",
            "--",
            sys.executable,
            "-c",
            "import time;print('before-timeout',flush=True);time.sleep(30)",
        ],
    )

    assert result.returncode == 124
    assert "before-timeout" in result.stdout
