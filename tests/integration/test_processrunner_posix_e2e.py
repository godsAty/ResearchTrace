"""Real POSIX process-group and cleanup coverage for ProcessRunner."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

from researchtrace.capture.process_runner import TIMEOUT_EXIT_CODE, run_command

pytestmark = pytest.mark.skipif(os.name != "posix", reason="requires real POSIX processes")


def _wait_for_pid_exit(pid: int, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not psutil.pid_exists(pid):
            return True
        time.sleep(0.02)
    return not psutil.pid_exists(pid)


def _kill_exact_process(pid: int) -> None:
    try:
        process = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    try:
        process.kill()
        process.wait(timeout=3)
    except (psutil.NoSuchProcess, psutil.TimeoutExpired):
        pass


def _assert_clean_result(result: object) -> None:
    diagnostics = result.diagnostics  # type: ignore[attr-defined]
    assert diagnostics["reader_threads_alive"] == []
    assert diagnostics["monitor_thread_alive"] is False
    assert diagnostics["stdout_pipe_closed"] is True
    assert diagnostics["stderr_pipe_closed"] is True
    assert not any(
        "Internal cleanup failure" in warning for warning in result.warnings  # type: ignore[attr-defined]
    )


def test_posix_natural_success_exit(tmp_path: Path) -> None:
    result = run_command(
        [sys.executable, "-c", "print('natural-success')"],
        tmp_path,
        monitor_resources=False,
    )

    assert result.exit_code == 0
    assert "natural-success" in "".join(result.stdout_lines)
    _assert_clean_result(result)


def test_posix_natural_nonzero_exit_is_preserved(tmp_path: Path) -> None:
    result = run_command(
        [sys.executable, "-c", "import sys;sys.exit(7)"],
        tmp_path,
        monitor_resources=False,
    )

    assert result.exit_code == 7
    assert result.timed_out is False
    _assert_clean_result(result)


def test_posix_grandchild_inheriting_both_pipes_is_reaped(tmp_path: Path) -> None:
    parent_code = (
        "import subprocess,sys;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
        "print(p.pid,flush=True)"
    )
    started = time.monotonic()
    result = run_command(
        [sys.executable, "-c", parent_code],
        tmp_path,
        monitor_resources=False,
    )
    grandchild_pid = int(result.stdout_lines[0].strip())
    try:
        assert result.exit_code == 0
        assert time.monotonic() - started < 5
        assert _wait_for_pid_exit(grandchild_pid)
        _assert_clean_result(result)
    finally:
        _kill_exact_process(grandchild_pid)


def test_posix_grandchild_using_devnull_is_reaped(tmp_path: Path) -> None:
    parent_code = (
        "import subprocess,sys;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],"
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
        "print(p.pid,flush=True)"
    )
    result = run_command(
        [sys.executable, "-c", parent_code],
        tmp_path,
        monitor_resources=False,
    )
    grandchild_pid = int(result.stdout_lines[0].strip())
    try:
        assert result.exit_code == 0
        assert _wait_for_pid_exit(grandchild_pid)
        _assert_clean_result(result)
    finally:
        _kill_exact_process(grandchild_pid)


def test_posix_recorded_descendant_escaping_group_is_reaped(tmp_path: Path) -> None:
    parent_code = (
        "import subprocess,sys,time;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],"
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);"
        "print(p.pid,flush=True);time.sleep(0.25)"
    )
    result = run_command(
        [sys.executable, "-c", parent_code],
        tmp_path,
        monitor_resources=False,
    )
    descendant_pid = int(result.stdout_lines[0].strip())
    try:
        assert result.exit_code == 0
        assert descendant_pid in result.diagnostics["recursive_descendants"]
        assert _wait_for_pid_exit(descendant_pid)
        _assert_clean_result(result)
    finally:
        _kill_exact_process(descendant_pid)


def test_posix_unrelated_process_group_is_not_terminated(tmp_path: Path) -> None:
    unrelated = subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(60)"],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        result = run_command(
            [sys.executable, "-c", "print('scoped-cleanup')"],
            tmp_path,
            monitor_resources=False,
        )
        assert result.exit_code == 0
        assert unrelated.poll() is None
        _assert_clean_result(result)
    finally:
        if unrelated.poll() is None:
            os.killpg(os.getpgid(unrelated.pid), signal.SIGKILL)
        unrelated.wait(timeout=5)


@pytest.mark.parametrize(
    "mode",
    ["no-output", "stdout", "stdout-stderr", "nonzero", "alternating"],
)
def test_posix_one_hundred_short_commands_release_resources(
    tmp_path: Path,
    mode: str,
) -> None:
    process = psutil.Process()
    threads_before = threading.active_count()
    fds_before = process.num_fds()
    children_before = {
        (child.pid, child.create_time()) for child in process.children(recursive=True)
    }

    for iteration in range(100):
        if mode == "no-output":
            code, expected = "pass", 0
        elif mode == "stdout":
            code, expected = "print('stdout')", 0
        elif mode == "stdout-stderr":
            code, expected = (
                "import os;os.write(1,b'stdout\\n');os.write(2,b'stderr\\n')",
                0,
            )
        elif mode == "nonzero":
            code, expected = "import sys;sys.exit(3)", 3
        elif iteration % 2:
            code, expected = "import sys;sys.exit(4)", 4
        else:
            code, expected = "print('ok')", 0
        result = run_command(
            [sys.executable, "-c", code],
            tmp_path,
            monitor_resources=False,
        )
        assert result.exit_code == expected, f"{mode=} {iteration=}"
        _assert_clean_result(result)

    time.sleep(0.1)
    children_after = {
        (child.pid, child.create_time()) for child in process.children(recursive=True)
    }
    assert children_after <= children_before
    assert threading.active_count() <= threads_before
    assert process.num_fds() <= fds_before + 2


def test_posix_large_stdout_and_stderr_do_not_deadlock(tmp_path: Path) -> None:
    size = 1024 * 1024
    result = run_command(
        [
            sys.executable,
            "-c",
            f"import os;os.write(1,b'o'*{size});os.write(2,b'e'*{size})",
        ],
        tmp_path,
        monitor_resources=False,
    )

    assert result.exit_code == 0
    assert len("".join(result.stdout_lines)) == size
    assert len("".join(result.stderr_lines)) == size
    _assert_clean_result(result)


def test_posix_timeout_terminates_and_reaps_process_group(tmp_path: Path) -> None:
    parent_code = (
        "import subprocess,sys,time;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
        "print(p.pid,flush=True);time.sleep(60)"
    )
    result = run_command(
        [sys.executable, "-c", parent_code],
        tmp_path,
        monitor_resources=False,
        timeout=0.5,
    )
    grandchild_pid = int(result.stdout_lines[0].strip())
    try:
        assert result.exit_code == TIMEOUT_EXIT_CODE
        assert result.timed_out is True
        assert _wait_for_pid_exit(grandchild_pid)
        _assert_clean_result(result)
    finally:
        _kill_exact_process(grandchild_pid)


@pytest.mark.parametrize("sent_signal", [signal.SIGINT, signal.SIGTERM])
def test_posix_signal_is_forwarded_and_tree_is_reaped(
    tmp_path: Path,
    sent_signal: signal.Signals,
) -> None:
    child_code = "import os,time;print('CHILD_READY',flush=True);time.sleep(60)"
    helper_code = (
        "import json,sys;"
        "from pathlib import Path;"
        "from researchtrace.capture.process_runner import run_command;"
        f"r=run_command([sys.executable,'-c',{child_code!r}],Path.cwd(),"
        "on_stdout=lambda line: print(line,flush=True),monitor_resources=False);"
        "print(json.dumps({'exit_code':r.exit_code,'interrupted':r.interrupted,"
        "'diagnostics':r.diagnostics,'warnings':r.warnings}),flush=True)"
    )
    env = dict(os.environ)
    src = str(Path(__file__).resolve().parents[2] / "src")
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    helper = subprocess.Popen(
        [sys.executable, "-u", "-c", helper_code],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    try:
        assert helper.stdout is not None
        assert helper.stdout.readline().strip() == "CHILD_READY"
        os.kill(helper.pid, sent_signal)
        stdout, stderr = helper.communicate(timeout=15)
        assert helper.returncode == 0, stderr
        evidence = json.loads(stdout.strip().splitlines()[-1])
        assert evidence["exit_code"] == 128 + sent_signal
        assert evidence["interrupted"] is True
        child_pid = int(evidence["diagnostics"]["child_pid"])
        assert _wait_for_pid_exit(child_pid)
        assert evidence["diagnostics"]["reader_threads_alive"] == []
        assert evidence["diagnostics"]["monitor_thread_alive"] is False
        assert not any(
            "Internal cleanup failure" in warning for warning in evidence["warnings"]
        )
    finally:
        if helper.poll() is None:
            os.killpg(os.getpgid(helper.pid), signal.SIGKILL)
            helper.wait(timeout=5)
