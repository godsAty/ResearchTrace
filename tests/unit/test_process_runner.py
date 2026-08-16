"""Process tree, pipe, timeout, and stress regression tests."""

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

from researchtrace.capture import process_runner
from researchtrace.capture.process_runner import RunResult, run_command


def _kill_if_alive(pid: int) -> None:
    try:
        process = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    try:
        process.kill()
        process.wait(timeout=3)
    except (psutil.NoSuchProcess, psutil.TimeoutExpired):
        pass


def _assert_process_identity_stopped(
    pid: int,
    create_time: float,
    result: RunResult,
) -> None:
    """Require the original PID identity to have stopped, with useful failure detail."""
    after_return: dict[str, object] = {"constructor": "success"}
    try:
        process = psutil.Process(pid)
        observed_create_time = process.create_time()
        same_identity = abs(observed_create_time - create_time) < 0.01
        after_return.update(
            {
                "create_time": observed_create_time,
                "same_identity": same_identity,
            }
        )
        if not same_identity:
            return
        after_return["status"] = process.status()
        after_return["is_running"] = process.is_running()
        try:
            after_return["wait_result"] = process.wait(timeout=0)
        except psutil.TimeoutExpired:
            after_return["wait_result"] = "timeout"
        assert after_return["wait_result"] != "timeout"
    except psutil.NoSuchProcess:
        after_return["constructor"] = "no_such_process"
        return
    except psutil.AccessDenied:
        after_return["constructor"] = "access_denied"
        pytest.fail(_process_cleanup_failure(pid, create_time, result, after_return))
    except AssertionError:
        pytest.fail(_process_cleanup_failure(pid, create_time, result, after_return))


def _process_cleanup_failure(
    pid: int,
    create_time: float,
    result: RunResult,
    after_return: dict[str, object],
) -> str:
    cleanup = result.diagnostics.get("windows_job_cleanup")
    diagnostics = {
        "grandchild_pid": pid,
        "grandchild_create_time_at_start": create_time,
        "windows_job_created": result.diagnostics.get("windows_job_created"),
        "windows_job_used": result.diagnostics.get("windows_job_used"),
        "windows_job_cleanup": cleanup,
        "after_return": after_return,
    }
    return "ProcessRunner returned before the original descendant identity stopped: " + json.dumps(
        diagnostics, sort_keys=True
    )


def test_grandchild_inheriting_pipes_is_cleaned_without_join_delay(tmp_path: Path) -> None:
    child_code = (
        "import json,psutil,subprocess,sys;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']);"
        "print(json.dumps({'pid':p.pid,'create_time':psutil.Process(p.pid).create_time()}),"
        "flush=True)"
    )
    started = time.monotonic()
    result = run_command(
        [sys.executable, "-c", child_code],
        tmp_path,
        monitor_resources=False,
    )
    elapsed = time.monotonic() - started
    grandchild = json.loads(result.stdout_lines[0])
    grandchild_pid = int(grandchild["pid"])
    grandchild_create_time = float(grandchild["create_time"])
    try:
        assert elapsed < 3
        _assert_process_identity_stopped(grandchild_pid, grandchild_create_time, result)
    finally:
        _kill_if_alive(grandchild_pid)


def test_grandchild_with_devnull_is_cleaned_after_parent_exit(tmp_path: Path) -> None:
    child_code = (
        "import json,psutil,subprocess,sys;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],"
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
        "print(json.dumps({'pid':p.pid,'create_time':psutil.Process(p.pid).create_time()}),"
        "flush=True)"
    )
    result = run_command(
        [sys.executable, "-c", child_code],
        tmp_path,
        monitor_resources=False,
    )
    grandchild = json.loads(result.stdout_lines[0])
    grandchild_pid = int(grandchild["pid"])
    grandchild_create_time = float(grandchild["create_time"])
    try:
        _assert_process_identity_stopped(grandchild_pid, grandchild_create_time, result)
        if os.name == "nt":
            assert result.diagnostics["windows_job_used"] is True
            job_cleanup = result.diagnostics["windows_job_cleanup"]
            assert isinstance(job_cleanup, dict)
            assert job_cleanup["termination_confirmed"] is True
            assert job_cleanup["active_at_wait_end"] == 0
    finally:
        _kill_if_alive(grandchild_pid)


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object stress test")
def test_devnull_grandchild_cleanup_is_stable_under_repetition(tmp_path: Path) -> None:
    for _ in range(25):
        test_grandchild_with_devnull_is_cleaned_after_parent_exit(tmp_path)


def _run_tracked_devnull_grandchild(tmp_path: Path) -> tuple[int, float, RunResult]:
    child_code = (
        "import json,psutil,subprocess,sys,time;"
        "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],"
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
        "print(json.dumps({'pid':p.pid,'create_time':psutil.Process(p.pid).create_time()}),"
        "flush=True);time.sleep(0.3)"
    )
    result = run_command(
        [sys.executable, "-c", child_code],
        tmp_path,
        monitor_resources=False,
    )
    grandchild = json.loads(result.stdout_lines[0])
    return int(grandchild["pid"]), float(grandchild["create_time"]), result


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object fallback test")
def test_windows_job_creation_failure_preserves_psutil_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(process_runner, "_create_windows_kill_job", lambda: None)

    grandchild_pid, grandchild_create_time, result = _run_tracked_devnull_grandchild(tmp_path)
    try:
        _assert_process_identity_stopped(grandchild_pid, grandchild_create_time, result)
        assert result.diagnostics["windows_job_created"] is False
        assert result.diagnostics["windows_job_used"] is False
        assert result.diagnostics["psutil_tree_cleanup_used"] is True
        assert any("creation failed" in warning for warning in result.warnings)
    finally:
        _kill_if_alive(grandchild_pid)


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object fallback test")
def test_windows_job_assignment_failure_preserves_psutil_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(process_runner, "_assign_windows_job", lambda _job, _child: False)

    grandchild_pid, grandchild_create_time, result = _run_tracked_devnull_grandchild(tmp_path)
    try:
        _assert_process_identity_stopped(grandchild_pid, grandchild_create_time, result)
        assert result.diagnostics["windows_job_created"] is True
        assert result.diagnostics["windows_job_assigned"] is False
        assert result.diagnostics["windows_job_used"] is False
        assert result.diagnostics["psutil_tree_cleanup_used"] is True
        assert any("assignment failed" in warning for warning in result.warnings)
    finally:
        _kill_if_alive(grandchild_pid)


def test_windows_job_deadline_is_reported_not_claimed_as_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        process_runner,
        "_query_windows_job_active_processes",
        lambda _job: 1,
    )
    monkeypatch.setattr(
        process_runner,
        "_terminate_windows_job_processes",
        lambda _job: None,
    )
    monkeypatch.setattr(process_runner, "_WINDOWS_JOB_WAIT_SECONDS", 0.0)
    warnings: list[str] = []

    diagnostics = process_runner._finalize_windows_job(123, warnings)

    assert diagnostics["termination_requested"] is True
    assert diagnostics["termination_succeeded"] is True
    assert diagnostics["termination_confirmed"] is False
    assert diagnostics["active_at_wait_end"] == 1
    assert any("deadline expired" in warning for warning in warnings)


def test_process_identity_rejects_pid_reuse(monkeypatch: pytest.MonkeyPatch) -> None:
    original = process_runner._ProcessIdentity(
        pid=123,
        create_time=10.0,
        pgid=None,
        sid=None,
        ppid=1,
    )
    reused = process_runner._ProcessIdentity(
        pid=123,
        create_time=11.0,
        pgid=None,
        sid=None,
        ppid=999,
    )
    monkeypatch.setattr(process_runner, "_snapshot_identity", lambda _pid: reused)

    assert process_runner._identity_exists(original) is False
    assert process_runner._identity_is_live(original) is False


def test_timeout_terminates_tree_and_preserves_output(tmp_path: Path) -> None:
    helper_script = Path(__file__).resolve().parent.parent / "helpers" / "timeout_helper.py"
    started = time.monotonic()
    result = run_command(
        [sys.executable, "-u", str(helper_script)],
        tmp_path,
        monitor_resources=False,
        timeout=2.0,
    )
    assert time.monotonic() - started < 10
    assert result.timed_out is True
    assert result.exit_code == 124
    assert "OUTPUT_BEFORE_TIMEOUT" in "".join(result.stdout_lines)
    assert result.diagnostics["reader_threads_alive"] == []
    assert result.diagnostics["monitor_thread_alive"] is False
    assert result.diagnostics["stdout_pipe_closed"] is True
    assert result.diagnostics["stderr_pipe_closed"] is True


def test_large_stdout_and_stderr_do_not_deadlock(tmp_path: Path) -> None:
    size = 512 * 1024
    code = f"import os;os.write(1,b'o'*{size});os.write(2,b'e'*{size})"
    result = run_command(
        [sys.executable, "-c", code],
        tmp_path,
        monitor_resources=False,
    )
    assert result.exit_code == 0
    assert len("".join(result.stdout_lines)) == size
    assert len("".join(result.stderr_lines)) == size


def test_non_utf8_output_is_replaced_not_crashed(tmp_path: Path) -> None:
    result = run_command(
        [sys.executable, "-c", "import os;os.write(1,b'\\xff\\xfe\\n')"],
        tmp_path,
        monitor_resources=False,
    )
    assert result.exit_code == 0
    assert "\ufffd" in "".join(result.stdout_lines)


def test_normal_exit_does_not_terminate_completed_tree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    terminate_calls = 0
    original_terminate_tree = process_runner._terminate_tree

    def record_terminate_tree(*args: object, **kwargs: object) -> None:
        nonlocal terminate_calls
        terminate_calls += 1
        original_terminate_tree(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(process_runner, "_terminate_tree", record_terminate_tree)

    result = run_command(
        [sys.executable, "-c", "print('completed')"],
        tmp_path,
        monitor_resources=False,
    )

    assert result.exit_code == 0
    assert terminate_calls == 0


def test_spawn_failure_is_explicit(tmp_path: Path) -> None:
    result = run_command(
        ["researchtrace-command-that-does-not-exist"],
        tmp_path,
        monitor_resources=False,
    )
    assert result.exit_code == -1
    assert any("Process execution error" in warning for warning in result.warnings)


@pytest.mark.skipif(os.name != "nt", reason="Windows console control event test")
def test_windows_ctrl_break_interrupts_complete_tree(tmp_path: Path) -> None:
    helper_code = (
        "import json,sys;"
        "from pathlib import Path;"
        "from researchtrace.capture.process_runner import run_command;"
        "r=run_command([sys.executable,'-c','import time;time.sleep(30)'],"
        "Path.cwd(),monitor_resources=False);"
        "print(json.dumps({'interrupted':r.interrupted,'exit_code':r.exit_code}))"
    )
    helper = subprocess.Popen(
        [sys.executable, "-c", helper_code],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        time.sleep(1)
        helper.send_signal(signal.CTRL_BREAK_EVENT)
        stdout, stderr = helper.communicate(timeout=10)
        assert helper.returncode == 0, stderr
        evidence = json.loads(stdout.strip().splitlines()[-1])
        assert evidence["interrupted"] is True
    finally:
        if helper.poll() is None:
            helper.kill()
            helper.wait(timeout=5)


@pytest.mark.skipif(os.name == "nt", reason="POSIX signal forwarding test")
@pytest.mark.parametrize("sent_signal", [signal.SIGINT, signal.SIGTERM])
def test_posix_signal_interrupts_complete_group(
    tmp_path: Path,
    sent_signal: signal.Signals,
) -> None:
    helper_script = Path(__file__).resolve().parent.parent / "helpers" / "signal_helper.py"
    ready = threading.Event()
    result_lines: list[str] = []

    def _read_stdout() -> None:
        assert helper.stdout is not None
        for line in helper.stdout:
            stripped = line.rstrip("\n")
            if "READY" in stripped:
                ready.set()
            else:
                result_lines.append(stripped)

    helper = subprocess.Popen(
        [sys.executable, "-u", str(helper_script)],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    reader = threading.Thread(target=_read_stdout, daemon=True)
    reader.start()
    try:
        assert ready.wait(timeout=10), "Helper did not emit READY before timeout"
        os.killpg(os.getpgid(helper.pid), sent_signal)
        helper.wait(timeout=10)
        reader.join(timeout=5)
        stderr = helper.stderr.read() if helper.stderr else ""  # type: ignore[union-attr]
        assert helper.returncode == 0, stderr
        evidence = json.loads(result_lines[-1])
        assert evidence["signal"] == sent_signal
    finally:
        if helper.poll() is None:
            helper.kill()
            helper.wait(timeout=5)


def test_one_hundred_short_commands_do_not_leak_threads_or_handles(tmp_path: Path) -> None:
    process = psutil.Process()
    threads_before = threading.active_count()
    handles_before = process.num_handles() if os.name == "nt" else process.num_fds()
    for _ in range(100):
        result = run_command(
            [sys.executable, "-c", "pass"],
            tmp_path,
            monitor_resources=False,
        )
        assert result.exit_code == 0
    time.sleep(0.1)
    handles_after = process.num_handles() if os.name == "nt" else process.num_fds()
    assert threading.active_count() <= threads_before
    assert handles_after <= handles_before + 2


@pytest.mark.skipif(os.name == "nt", reason="POSIX zombie status is not exposed on Windows")
def test_no_posix_zombies_after_short_commands(tmp_path: Path) -> None:
    for _ in range(10):
        assert run_command([sys.executable, "-c", "pass"], tmp_path).exit_code == 0
    zombies = [
        child
        for child in psutil.Process().children(recursive=True)
        if child.status() == psutil.STATUS_ZOMBIE
    ]
    assert zombies == []
