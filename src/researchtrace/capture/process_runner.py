"""Process execution with deterministic tree, pipe, and thread cleanup."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, cast

import psutil

from researchtrace.capture.resource_monitor import ResourceSummary

if TYPE_CHECKING:
    from collections.abc import Callable

TIMEOUT_EXIT_CODE = 124
_TRACK_INTERVAL_SECONDS = 0.02
_TERMINATE_GRACE_SECONDS = 1.0
_KILL_GRACE_SECONDS = 2.0
_WINDOWS_JOB_WAIT_SECONDS = 2.0
_WINDOWS_JOB_POLL_SECONDS = 0.02
_WINDOWS_JOB_TERMINATE_EXIT_CODE = 1
_READER_DRAIN_SECONDS = 0.25
_READER_STOP_SECONDS = 1.0
_SUBREAPER_LOCK = threading.Lock()
_SUBREAPER_USERS = 0
_SUBREAPER_PREVIOUSLY_ENABLED = False


@dataclass(frozen=True)
class _ProcessIdentity:
    """Stable-enough process identity for bounded descendant cleanup."""

    pid: int
    create_time: float
    pgid: int | None
    sid: int | None
    ppid: int


def _windows_wrapper_command(command: list[str]) -> list[str]:
    """Delay the real command until its wrapper can be assigned to a Job Object."""
    wrapper = (
        "import subprocess,sys,time;"
        "time.sleep(0.1);"
        "p=subprocess.Popen(sys.argv[1:]);"
        "raise SystemExit(p.wait())"
    )
    return [sys.executable, "-c", wrapper, *command]


def _create_windows_kill_job() -> int | None:
    """Create a Windows Job Object that kills all members when closed."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class JobObjectBasicLimitInformation(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JobObjectExtendedLimitInformation(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JobObjectBasicLimitInformation),
            ("IoInfo", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    handle = kernel32.CreateJobObjectW(None, None)
    if not handle:
        return None
    information = JobObjectExtendedLimitInformation()
    information.BasicLimitInformation.LimitFlags = 0x00002000
    configured = kernel32.SetInformationJobObject(
        handle,
        9,
        ctypes.byref(information),
        ctypes.sizeof(information),
    )
    if not configured:
        kernel32.CloseHandle(handle)
        return None
    return int(handle)


def _assign_windows_job(job_handle: int, child: subprocess.Popen[bytes]) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    child_handle = int(cast("Any", child)._handle)
    return bool(kernel32.AssignProcessToJobObject(job_handle, child_handle))


def _close_windows_job(job_handle: int) -> None:
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle(job_handle)


def _query_windows_job_active_processes(job_handle: int) -> int:
    """Return the documented count of processes currently associated with a Job."""
    if sys.platform != "win32":
        raise OSError("Windows Job Objects are unavailable on this platform")
    import ctypes
    from ctypes import wintypes

    class JobObjectBasicAccountingInformation(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_longlong),
            ("TotalKernelTime", ctypes.c_longlong),
            ("ThisPeriodTotalUserTime", ctypes.c_longlong),
            ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryInformationJobObject.restype = wintypes.BOOL
    information = JobObjectBasicAccountingInformation()
    succeeded = kernel32.QueryInformationJobObject(
        job_handle,
        1,
        ctypes.byref(information),
        ctypes.sizeof(information),
        None,
    )
    if not succeeded:
        error = ctypes.get_last_error()
        raise OSError(error, f"QueryInformationJobObject failed with WinError {error}")
    return int(information.ActiveProcesses)


def _terminate_windows_job_processes(job_handle: int) -> None:
    """Request termination of every process associated with the exact Job identity."""
    if sys.platform != "win32":
        raise OSError("Windows Job Objects are unavailable on this platform")
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateJobObject.restype = wintypes.BOOL
    if not kernel32.TerminateJobObject(job_handle, _WINDOWS_JOB_TERMINATE_EXIT_CODE):
        error = ctypes.get_last_error()
        raise OSError(error, f"TerminateJobObject failed with WinError {error}")


def _finalize_windows_job(
    job_handle: int,
    warnings: list[str],
) -> dict[str, object]:
    """Terminate an assigned Job and confirm zero active processes before close."""
    diagnostics: dict[str, object] = {
        "deadline_seconds": _WINDOWS_JOB_WAIT_SECONDS,
        "active_before_termination": None,
        "termination_requested": False,
        "termination_succeeded": None,
        "termination_confirmed": False,
        "active_at_wait_end": None,
        "wait_duration_seconds": 0.0,
    }
    try:
        active_processes = _query_windows_job_active_processes(job_handle)
        diagnostics["active_before_termination"] = active_processes
    except OSError as exc:
        active_processes = None
        diagnostics["initial_query_error"] = str(exc)

    if active_processes == 0:
        diagnostics["termination_confirmed"] = True
        diagnostics["active_at_wait_end"] = 0
        return diagnostics

    diagnostics["termination_requested"] = True
    try:
        _terminate_windows_job_processes(job_handle)
        diagnostics["termination_succeeded"] = True
    except OSError as exc:
        diagnostics["termination_succeeded"] = False
        diagnostics["terminate_error"] = str(exc)
        warnings.append(f"Unable to terminate Windows Job Object: {exc}")
        return diagnostics

    wait_started = time.monotonic()
    deadline = wait_started + _WINDOWS_JOB_WAIT_SECONDS
    waiter = threading.Event()
    while True:
        try:
            active_processes = _query_windows_job_active_processes(job_handle)
            diagnostics["active_at_wait_end"] = active_processes
        except OSError as exc:
            diagnostics["query_error"] = str(exc)
            warnings.append(f"Unable to confirm Windows Job Object termination: {exc}")
            break
        if active_processes == 0:
            diagnostics["termination_confirmed"] = True
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            warnings.append(
                "Windows Job Object termination deadline expired with "
                f"{active_processes} active process(es)."
            )
            break
        waiter.wait(min(_WINDOWS_JOB_POLL_SECONDS, remaining))
    diagnostics["wait_duration_seconds"] = time.monotonic() - wait_started
    return diagnostics


@dataclass
class RunResult:
    """Result of a wrapped process execution."""

    exit_code: int | None = None
    stdout_lines: list[str] = field(default_factory=list)
    stderr_lines: list[str] = field(default_factory=list)
    started_at: float | None = None
    finished_at: float | None = None
    duration_ms: int = 0
    interrupted: bool = False
    timed_out: bool = False
    warnings: list[str] = field(default_factory=list)
    resource_summary: ResourceSummary | None = None
    diagnostics: dict[str, object] = field(default_factory=dict)


def _descriptor_count() -> int | None:
    process = psutil.Process()
    try:
        if hasattr(process, "num_fds"):
            return int(process.num_fds())
        return int(process.num_handles())
    except (psutil.AccessDenied, psutil.Error):
        return None


def _zombie_count() -> int | None:
    if sys.platform == "win32":
        return 0
    try:
        return sum(
            bool(child.status() == psutil.STATUS_ZOMBIE)
            for child in psutil.Process().children(recursive=True)
        )
    except (psutil.AccessDenied, psutil.Error):
        return None


def _snapshot_descendants(pid: int) -> list[psutil.Process]:
    try:
        return cast("list[psutil.Process]", psutil.Process(pid).children(recursive=True))
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return []


def _snapshot_identity(pid: int) -> _ProcessIdentity | None:
    try:
        process = psutil.Process(pid)
        create_time = process.create_time()
        ppid = process.ppid()
        pgid = None if sys.platform == "win32" else int(cast("Any", os).getpgid(pid))
        sid = None if sys.platform == "win32" else int(cast("Any", os).getsid(pid))
        return _ProcessIdentity(
            pid=pid,
            create_time=create_time,
            pgid=pgid,
            sid=sid,
            ppid=ppid,
        )
    except (OSError, psutil.Error):
        return None


def _identity_exists(identity: _ProcessIdentity) -> bool:
    current = _snapshot_identity(identity.pid)
    return bool(current is not None and abs(current.create_time - identity.create_time) < 0.01)


def _identity_is_live(identity: _ProcessIdentity) -> bool:
    if not _identity_exists(identity):
        return False
    try:
        return bool(psutil.Process(identity.pid).status() != psutil.STATUS_ZOMBIE)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def _snapshot_posix_group(pgid: int, sid: int | None) -> dict[int, _ProcessIdentity]:
    members: dict[int, _ProcessIdentity] = {}
    for pid in psutil.pids():
        identity = _snapshot_identity(pid)
        if identity is None or identity.pgid != pgid:
            continue
        if sid is not None and identity.sid != sid:
            continue
        members[pid] = identity
    return members


def _acquire_linux_subreaper(warnings: list[str]) -> bool:
    """Make orphaned grandchildren waitable by this process on Linux."""
    if not sys.platform.startswith("linux"):
        return False

    import ctypes

    global _SUBREAPER_PREVIOUSLY_ENABLED, _SUBREAPER_USERS
    with _SUBREAPER_LOCK:
        if _SUBREAPER_USERS == 0:
            libc = ctypes.CDLL(None, use_errno=True)
            current = ctypes.c_int()
            if libc.prctl(37, ctypes.byref(current), 0, 0, 0) != 0:
                error = ctypes.get_errno()
                warnings.append(f"Unable to query Linux child-subreaper state (errno {error}).")
                return False
            _SUBREAPER_PREVIOUSLY_ENABLED = bool(current.value)
            if not _SUBREAPER_PREVIOUSLY_ENABLED and libc.prctl(36, 1, 0, 0, 0) != 0:
                error = ctypes.get_errno()
                warnings.append(f"Unable to enable Linux child-subreaper state (errno {error}).")
                return False
        _SUBREAPER_USERS += 1
    return True


def _release_linux_subreaper(acquired: bool, warnings: list[str]) -> None:
    if not acquired or not sys.platform.startswith("linux"):
        return

    import ctypes

    global _SUBREAPER_PREVIOUSLY_ENABLED, _SUBREAPER_USERS
    with _SUBREAPER_LOCK:
        _SUBREAPER_USERS -= 1
        if _SUBREAPER_USERS != 0 or _SUBREAPER_PREVIOUSLY_ENABLED:
            return
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(36, 0, 0, 0, 0) != 0:
            error = ctypes.get_errno()
            warnings.append(f"Unable to restore Linux child-subreaper state (errno {error}).")


def _reap_posix_descendants(
    identities: dict[int, _ProcessIdentity],
    direct_child_pid: int,
    warnings: list[str],
) -> None:
    """Reap only recorded descendants, with create-time protection against PID reuse."""
    pending = {pid: identity for pid, identity in identities.items() if pid != direct_child_pid}
    deadline = time.monotonic() + _KILL_GRACE_SECONDS
    while pending and time.monotonic() < deadline:
        for pid, identity in list(pending.items()):
            if not _identity_exists(identity):
                pending.pop(pid, None)
                continue
            try:
                waited_pid, _ = os.waitpid(pid, int(getattr(os, "WNOHANG", 1)))
            except ChildProcessError:
                continue
            except OSError:
                continue
            if waited_pid == pid:
                pending.pop(pid, None)
        if pending:
            time.sleep(0.02)
    remaining = [identity for identity in pending.values() if _identity_exists(identity)]
    if remaining:
        warnings.append(
            "POSIX could not confirm reaping of descendant identities: "
            + ", ".join(f"{identity.pid}@{identity.create_time:.6f}" for identity in remaining)
        )


def _process_group_exists(pgid: int) -> bool:
    try:
        cast("Any", os).killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _process_group_has_live_members(pgid: int, sid: int | None = None) -> bool:
    """Return whether a POSIX process group still contains a non-zombie member."""
    saw_inaccessible_member = False
    for identity in _snapshot_posix_group(pgid, sid).values():
        try:
            if psutil.Process(identity.pid).status() != psutil.STATUS_ZOMBIE:
                return True
        except (psutil.NoSuchProcess, ProcessLookupError):
            continue
        except (PermissionError, psutil.AccessDenied, OSError):
            saw_inaccessible_member = True
    return saw_inaccessible_member and _process_group_exists(pgid)


def _wait_for_group_exit(pgid: int, sid: int | None, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _process_group_has_live_members(pgid, sid):
            return True
        time.sleep(0.02)
    return not _process_group_has_live_members(pgid, sid)


def _terminate_posix_group(
    pgid: int,
    sid: int | None,
    warnings: list[str],
) -> dict[int, _ProcessIdentity]:
    members = _snapshot_posix_group(pgid, sid)
    if not _process_group_exists(pgid):
        return members
    try:
        cast("Any", os).killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return members
    except OSError as exc:
        warnings.append(f"Unable to terminate process group {pgid}: {exc}")
        return members
    if _wait_for_group_exit(pgid, sid, _TERMINATE_GRACE_SECONDS):
        members.update(_snapshot_posix_group(pgid, sid))
        return members
    members.update(_snapshot_posix_group(pgid, sid))
    try:
        cast("Any", os).killpg(pgid, getattr(signal, "SIGKILL", 9))
    except ProcessLookupError:
        return members
    except OSError as exc:
        warnings.append(f"Unable to kill process group {pgid}: {exc}")
        return members
    if not _wait_for_group_exit(pgid, sid, _KILL_GRACE_SECONDS):
        warnings.append(f"Process group {pgid} remained visible after SIGKILL.")
    members.update(_snapshot_posix_group(pgid, sid))
    return members


def _terminate_posix_identities(
    identities: dict[int, _ProcessIdentity],
    warnings: list[str],
) -> None:
    """Terminate recorded descendants that escaped the original process group."""
    alive = [identity for identity in identities.values() if _identity_is_live(identity)]
    for identity in alive:
        try:
            os.kill(identity.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            continue
        except OSError as exc:
            warnings.append(
                f"Unable to terminate descendant {identity.pid}@{identity.create_time:.6f}: {exc}"
            )
    deadline = time.monotonic() + _TERMINATE_GRACE_SECONDS
    while alive and time.monotonic() < deadline:
        alive = [identity for identity in alive if _identity_is_live(identity)]
        if alive:
            time.sleep(0.02)
    for identity in alive:
        try:
            os.kill(identity.pid, getattr(signal, "SIGKILL", 9))
        except (ProcessLookupError, PermissionError):
            continue
        except OSError as exc:
            warnings.append(
                f"Unable to kill descendant {identity.pid}@{identity.create_time:.6f}: {exc}"
            )
    deadline = time.monotonic() + _KILL_GRACE_SECONDS
    while alive and time.monotonic() < deadline:
        alive = [identity for identity in alive if _identity_is_live(identity)]
        if alive:
            time.sleep(0.02)
    if alive:
        warnings.append(
            "POSIX descendants remained live after SIGKILL: "
            + ", ".join(f"{identity.pid}@{identity.create_time:.6f}" for identity in alive)
        )


def _terminate_windows_tree(
    child: subprocess.Popen[bytes],
    descendant_pids: set[int],
    warnings: list[str],
) -> None:
    processes: dict[int, psutil.Process] = {}
    for process in _snapshot_descendants(child.pid):
        processes[process.pid] = process
    for pid in descendant_pids:
        with suppress(psutil.NoSuchProcess):
            processes[pid] = psutil.Process(pid)
    if child.poll() is None:
        with suppress(psutil.NoSuchProcess):
            processes[child.pid] = psutil.Process(child.pid)

    # Descendants first prevents a still-running child from immediately replacing
    # them. CREATE_NEW_PROCESS_GROUP alone is not a Windows tree-kill primitive.
    ordered = sorted(processes.values(), key=lambda item: item.pid == child.pid)
    for process in ordered:
        with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            process.terminate()
    _, alive = psutil.wait_procs(ordered, timeout=_TERMINATE_GRACE_SECONDS)
    for process in alive:
        with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            process.kill()
    _, alive = psutil.wait_procs(alive, timeout=_KILL_GRACE_SECONDS)
    if alive:
        warnings.append(
            "Windows could not confirm termination of process IDs: "
            + ", ".join(str(process.pid) for process in alive)
        )


def _terminate_tree(
    child: subprocess.Popen[bytes],
    pgid: int | None,
    sid: int | None,
    descendants: dict[int, _ProcessIdentity],
    warnings: list[str],
) -> None:
    if sys.platform == "win32":
        _terminate_windows_tree(child, set(descendants), warnings)
    elif pgid is not None:
        descendants.update(_terminate_posix_group(pgid, sid, warnings))
        _terminate_posix_identities(descendants, warnings)
    if child.poll() is None:
        try:
            child.wait(timeout=_KILL_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            child.kill()
            try:
                child.wait(timeout=_KILL_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                warnings.append(f"Direct child {child.pid} could not be reaped.")
    if sys.platform != "win32":
        _reap_posix_descendants(descendants, child.pid, warnings)


def _tree_cleanup_required(
    child: subprocess.Popen[bytes],
    pgid: int | None,
    sid: int | None,
    descendants: dict[int, _ProcessIdentity],
    *,
    forced: bool,
) -> bool:
    """Avoid signalling a completed command unless its process tree is still alive."""
    if forced or child.poll() is None:
        return True
    if sys.platform == "win32":
        return any(_identity_exists(identity) for identity in descendants.values())
    return (pgid is not None and _process_group_has_live_members(pgid, sid)) or any(
        _identity_is_live(identity) for identity in descendants.values()
    )


def run_command(
    command: list[str],
    cwd: Path,
    on_stdout: Callable[[str], None] | None = None,
    on_stderr: Callable[[str], None] | None = None,
    env: dict[str, str] | None = None,
    monitor_resources: bool = True,
    timeout: float | None = None,
    tail_buffer_size: int = 500,
) -> RunResult:
    """Execute a command and deterministically clean its entire process tree.

    Args:
        tail_buffer_size: Maximum number of stdout/stderr lines kept in memory.
            The oldest lines are discarded when the limit is exceeded, providing
            a bounded-memory tail for CLI feedback and error diagnosis.
    """
    result = RunResult(started_at=time.time())
    effective_env = dict(os.environ)
    if env:
        effective_env.update(env)

    child: subprocess.Popen[bytes] | None = None
    pgid: int | None = None
    sid: int | None = None
    windows_job: int | None = None
    subreaper_acquired = False
    tracker_stop = threading.Event()
    interrupted = threading.Event()
    received_signal: int | None = None
    descendant_identities: dict[int, _ProcessIdentity] = {}
    descendants_lock = threading.Lock()
    resource_summary = ResourceSummary()
    tracker_thread: threading.Thread | None = None
    stdout_thread: threading.Thread | None = None
    stderr_thread: threading.Thread | None = None
    old_handlers: dict[int, Any] = {}
    tree_cleanup_done = False
    cleanup_required: bool | None = None
    psutil_tree_cleanup_used = False
    windows_job_created = False
    windows_job_assigned = False
    windows_job_cleanup: dict[str, object] | None = None
    wait_started = 0.0
    wait_finished = 0.0
    join_started = 0.0
    thread_count_before = threading.active_count()
    fd_count_before = _descriptor_count()
    zombie_count_before = _zombie_count()

    def _record_and_signal(signum: int, _frame: object) -> None:
        nonlocal received_signal
        received_signal = signum
        interrupted.set()
        if child is None:
            return
        if sys.platform != "win32" and pgid is not None:
            with suppress(OSError, ProcessLookupError):
                os.killpg(pgid, signum)
        elif child.poll() is None:
            with suppress(OSError, ValueError):
                sigbreak = int(getattr(signal, "SIGBREAK", signal.SIGTERM))
                console_signal = (
                    int(getattr(signal, "CTRL_BREAK_EVENT", sigbreak))
                    if signum in (signal.SIGINT, sigbreak)
                    else signum
                )
                child.send_signal(console_signal)

    try:
        sigbreak = int(getattr(signal, "SIGBREAK", signal.SIGTERM))
        signal_set = (
            (signal.SIGINT, sigbreak)
            if sys.platform == "win32"
            else (signal.SIGINT, signal.SIGTERM)
        )
        for registered_signal in signal_set:
            old_handlers[registered_signal] = signal.signal(registered_signal, _record_and_signal)
    except (OSError, ValueError):
        old_handlers.clear()

    try:
        executable = command[0] if command else ""
        if not executable:
            raise ValueError("Command cannot be empty.")
        if os.path.dirname(executable):
            if not Path(executable).is_file():
                raise FileNotFoundError(executable)
        elif shutil.which(executable, path=effective_env.get("PATH")) is None:
            raise FileNotFoundError(executable)
        creation_flags = (
            int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            if sys.platform == "win32"
            else 0
        )
        launch_command = _windows_wrapper_command(command) if sys.platform == "win32" else command
        if sys.platform == "win32":
            child = subprocess.Popen(
                launch_command,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=effective_env,
                shell=False,
                creationflags=creation_flags,
            )
        else:
            subreaper_acquired = _acquire_linux_subreaper(result.warnings)
            child = subprocess.Popen(
                launch_command,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=effective_env,
                shell=False,
                start_new_session=True,
            )
        if sys.platform == "win32":
            windows_job = _create_windows_kill_job()
            windows_job_created = windows_job is not None
            if windows_job is None:
                result.warnings.append(
                    "Windows Job Object creation failed; using psutil tree fallback."
                )
            elif not _assign_windows_job(windows_job, child):
                result.warnings.append(
                    "Windows Job Object assignment failed; using psutil tree fallback."
                )
                _close_windows_job(windows_job)
                windows_job = None
            else:
                windows_job_assigned = True
        pgid = child.pid if sys.platform == "win32" else int(cast("Any", os).getpgid(child.pid))
        sid = None if sys.platform == "win32" else int(cast("Any", os).getsid(child.pid))
        result.diagnostics.update(
            {
                "child_pid": child.pid,
                "process_group": pgid,
                "session_id": sid,
                "linux_subreaper": subreaper_acquired,
            }
        )

        def _track_tree() -> None:
            tracked_root: psutil.Process | None
            try:
                tracked_root = psutil.Process(child.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                tracked_root = None
            started = time.monotonic()
            while not tracker_stop.is_set():
                if tracked_root is not None:
                    try:
                        descendants = tracked_root.children(recursive=True)
                        with descendants_lock:
                            for process in descendants:
                                identity = _snapshot_identity(process.pid)
                                if identity is not None:
                                    descendant_identities[identity.pid] = identity
                        if monitor_resources:
                            processes = [tracked_root, *descendants]
                            memory = 0
                            for process in processes:
                                with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
                                    memory += process.memory_info().rss
                            resource_summary.peak_memory_bytes = max(
                                resource_summary.peak_memory_bytes,
                                memory,
                            )
                            resource_summary.child_process_count = max(
                                resource_summary.child_process_count,
                                len(descendants),
                            )
                            try:
                                cpu = tracked_root.cpu_times()
                                resource_summary.cpu_time_user = cpu.user
                                resource_summary.cpu_time_system = cpu.system
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        tracked_root = None
                tracker_stop.wait(_TRACK_INTERVAL_SECONDS)
            resource_summary.wall_time_seconds = time.monotonic() - started

        tracker_thread = threading.Thread(
            target=_track_tree,
            name=f"rtrace-monitor-{child.pid}",
        )
        tracker_thread.start()

        stdout_buffer: list[str] = []
        stderr_buffer: list[str] = []

        def _read_pipe(
            pipe: BinaryIO,
            buffer: list[str],
            callback: Callable[[str], None] | None,
        ) -> None:
            try:
                for raw_line in iter(pipe.readline, b""):
                    line = raw_line.decode("utf-8", errors="replace")
                    buffer.append(line)
                    if len(buffer) > tail_buffer_size:
                        buffer.pop(0)  # Remove oldest line to keep bounded
                    if callback:
                        callback(line.rstrip("\r\n"))
            except (OSError, ValueError):
                pass

        stdout_thread = threading.Thread(
            target=_read_pipe,
            args=(cast("BinaryIO", child.stdout), stdout_buffer, on_stdout),
            name=f"rtrace-stdout-{child.pid}",
        )
        stderr_thread = threading.Thread(
            target=_read_pipe,
            args=(cast("BinaryIO", child.stderr), stderr_buffer, on_stderr),
            name=f"rtrace-stderr-{child.pid}",
        )
        stdout_thread.start()
        stderr_thread.start()

        wait_started = time.monotonic()
        deadline = None if timeout is None else wait_started + timeout
        while child.poll() is None and not interrupted.is_set():
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                result.timed_out = True
                result.warnings.append(f"Command timed out after {timeout:g} seconds.")
                break
            wait_slice = 0.1 if remaining is None else min(0.1, remaining)
            try:
                child.wait(timeout=wait_slice)
            except subprocess.TimeoutExpired:
                continue
            except KeyboardInterrupt:
                interrupted.set()
                break
        wait_finished = time.monotonic()

        tracker_stop.set()
        if tracker_thread is not None:
            tracker_thread.join(timeout=_READER_STOP_SECONDS)
            if tracker_thread.is_alive():
                result.warnings.append(f"Monitor thread {tracker_thread.name} did not exit.")

        with descendants_lock:
            tracked_descendants = dict(descendant_identities)
        if sys.platform != "win32" and pgid is not None:
            group_snapshot = _snapshot_posix_group(pgid, sid)
            group_snapshot.pop(child.pid, None)
            tracked_descendants.update(group_snapshot)
        cleanup_required = _tree_cleanup_required(
            child,
            pgid,
            sid,
            tracked_descendants,
            forced=result.timed_out or interrupted.is_set(),
        )
        if cleanup_required:
            _terminate_tree(child, pgid, sid, tracked_descendants, result.warnings)
            tree_cleanup_done = True
            psutil_tree_cleanup_used = sys.platform == "win32"
            with descendants_lock:
                descendant_identities.update(tracked_descendants)
        if windows_job is not None:
            windows_job_cleanup = _finalize_windows_job(windows_job, result.warnings)
            _close_windows_job(windows_job)
            windows_job = None

        join_started = time.monotonic()
        for reader in (stdout_thread, stderr_thread):
            if reader is not None:
                reader.join(timeout=_READER_DRAIN_SECONDS)
                if reader.is_alive():
                    result.warnings.append(
                        f"Reader thread {reader.name} exceeded the pipe-drain window."
                    )
        for pipe in (child.stdout, child.stderr):
            if pipe is not None and not pipe.closed:
                pipe.close()
        for final_reader in (stdout_thread, stderr_thread):
            if final_reader is not None and final_reader.is_alive():
                final_reader.join(timeout=_READER_STOP_SECONDS)

        if result.timed_out:
            result.exit_code = TIMEOUT_EXIT_CODE
        elif received_signal is not None and sys.platform != "win32":
            result.exit_code = 128 + received_signal
        elif child.returncode is not None:
            # On POSIX, negative returncode means killed by signal N.
            # Convention: exit_code = 128 + N (e.g. SIGINT=130, SIGTERM=143).
            if child.returncode < 0 and hasattr(signal, "Signals"):
                result.exit_code = 128 + abs(child.returncode)
            else:
                result.exit_code = child.returncode
        else:
            result.exit_code = -1
        result.stdout_lines = stdout_buffer
        result.stderr_lines = stderr_buffer
        result.interrupted = interrupted.is_set()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result.warnings.append(f"Process execution error: {exc}")
        result.exit_code = -1
    finally:
        tracker_stop.set()
        if tracker_thread is not None and tracker_thread.is_alive():
            tracker_thread.join(timeout=_READER_STOP_SECONDS)
        if child is not None:
            with descendants_lock:
                final_descendants = dict(descendant_identities)
            if sys.platform != "win32" and pgid is not None:
                final_group_snapshot = _snapshot_posix_group(pgid, sid)
                final_group_snapshot.pop(child.pid, None)
                final_descendants.update(final_group_snapshot)
            final_cleanup_required = _tree_cleanup_required(
                child,
                pgid,
                sid,
                final_descendants,
                forced=child.poll() is None,
            )
            if cleanup_required is None:
                cleanup_required = final_cleanup_required
            if not tree_cleanup_done and final_cleanup_required:
                _terminate_tree(child, pgid, sid, final_descendants, result.warnings)
                tree_cleanup_done = True
                psutil_tree_cleanup_used = sys.platform == "win32"
                with descendants_lock:
                    descendant_identities.update(final_descendants)
            if windows_job is not None:
                windows_job_cleanup = _finalize_windows_job(windows_job, result.warnings)
                _close_windows_job(windows_job)
                windows_job = None
            for pipe in (child.stdout, child.stderr):
                if pipe is not None and not pipe.closed:
                    pipe.close()
        for cleanup_reader in (stdout_thread, stderr_thread):
            if cleanup_reader is not None and cleanup_reader.is_alive():
                cleanup_reader.join(timeout=_READER_STOP_SECONDS)
        cleanup_threads = [
            cleanup_thread.name
            for cleanup_thread in (tracker_thread, stdout_thread, stderr_thread)
            if cleanup_thread is not None and cleanup_thread.is_alive()
        ]
        if cleanup_threads:
            result.warnings.append(
                "Internal cleanup failure; threads did not exit: " + ", ".join(cleanup_threads)
            )
            result.exit_code = -1
        _release_linux_subreaper(subreaper_acquired, result.warnings)
        for signal_number, handler in old_handlers.items():
            with suppress(OSError, ValueError):
                signal.signal(signal_number, handler)

        result.resource_summary = resource_summary
        result.finished_at = time.time()
        if result.started_at is not None:
            result.duration_ms = int((result.finished_at - result.started_at) * 1000)
        with descendants_lock:
            descendant_snapshot = sorted(descendant_identities)
            descendant_identity_snapshot = [
                {
                    "pid": identity.pid,
                    "create_time": identity.create_time,
                    "pgid": identity.pgid,
                    "sid": identity.sid,
                    "ppid": identity.ppid,
                }
                for identity in sorted(descendant_identities.values(), key=lambda item: item.pid)
            ]
        result.diagnostics.update(
            {
                "direct_child_status": None if child is None else child.returncode,
                "recursive_descendants": descendant_snapshot,
                "descendant_identities": descendant_identity_snapshot,
                "received_signal": received_signal,
                "reader_threads_alive": [
                    reader_thread.name
                    for reader_thread in (stdout_thread, stderr_thread)
                    if reader_thread is not None and reader_thread.is_alive()
                ],
                "monitor_thread_alive": bool(tracker_thread and tracker_thread.is_alive()),
                "stdout_pipe_closed": bool(
                    child is None or child.stdout is None or child.stdout.closed
                ),
                "stderr_pipe_closed": bool(
                    child is None or child.stderr is None or child.stderr.closed
                ),
                "wait_duration_seconds": max(0.0, wait_finished - wait_started),
                "join_duration_seconds": max(0.0, time.monotonic() - join_started)
                if join_started
                else 0.0,
                "fd_count_before": fd_count_before,
                "fd_count_after": _descriptor_count(),
                "thread_count_before": thread_count_before,
                "thread_count_after": threading.active_count(),
                "zombie_count_before": zombie_count_before,
                "zombie_count_after": _zombie_count(),
                "windows_job_created": windows_job_created,
                "windows_job_assigned": windows_job_assigned,
                "windows_job_used": windows_job_created and windows_job_assigned,
                "tracker_saw_descendant_count": len(descendant_identity_snapshot),
                "cleanup_required": cleanup_required,
                "psutil_tree_cleanup_used": psutil_tree_cleanup_used,
                "windows_job_cleanup": windows_job_cleanup,
            }
        )

    return result
