"""Standard-library Windows launcher support for the installed ResearchTrace wheel."""

from __future__ import annotations

import os
import sys

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

import argparse
import hashlib
import http.server
import json
import re
import socket
import subprocess
import threading
import time
import tempfile
import traceback
import urllib.error
import urllib.request
import uuid
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_VERSION = "0.1.0"
LOOPBACK = "127.0.0.1"
HEALTH_PATH = "/api/v1/health"
START_TIMEOUT = 45.0
STOP_TIMEOUT = 20.0
CONTROL_TIMEOUT = 3.0
STATE_NAME = "launcher-state.json"
CONFIG_NAME = "launcher-config.json"
LOCK_NAME = "launcher.lock"


def local_app_data() -> Path:
    value = os.environ.get("LOCALAPPDATA")
    if not value:
        value = str(Path.home() / "AppData" / "Local")
    return Path(value)


def user_profile() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home())))


def app_data_dir() -> Path:
    return local_app_data() / "ResearchTrace"


def default_project_dir() -> Path:
    return user_profile() / "Documents" / "ResearchTrace Projects" / "Default Project"


def default_config() -> dict[str, Any]:
    return {"project_dir": str(default_project_dir()), "open_browser": True}


def load_launcher_config(path: Path | None = None) -> dict[str, Any]:
    config = default_config()
    target = path or app_data_dir() / CONFIG_NAME
    if not target.is_file():
        return config
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            project = raw.get("project_dir")
            if isinstance(project, str) and project.strip():
                config["project_dir"] = project
            browser = raw.get("open_browser")
            if isinstance(browser, bool):
                config["open_browser"] = browser
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    return config


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def read_state(path: Path | None = None) -> dict[str, Any] | None:
    target = path or app_data_dir() / STATE_NAME
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def redact(text: str, sensitive_paths: list[str | Path] | tuple[str | Path, ...] = ()) -> str:
    result = str(text)
    path_replacements = [
        str(Path(__file__).resolve().parent.parent),
        str(Path(__file__).resolve().parent.parent.parent),
        str(user_profile()),
        str(local_app_data()),
        str(app_data_dir()),
        str(default_project_dir()),
        tempfile.gettempdir(),
        os.environ.get("TEMP", ""),
        os.environ.get("TMP", ""),
        *(str(value) for value in sensitive_paths),
    ]
    for value in sorted({v.rstrip("\\/") for v in path_replacements if v}, key=len, reverse=True):
        variants = {value, value.replace("\\", "/")}
        for variant in variants:
            result = re.sub(re.escape(variant), "<LOCAL_PATH>", result, flags=re.IGNORECASE)
    username = os.environ.get("USERNAME", "")
    if username:
        result = re.sub(re.escape(username), "<USER>", result, flags=re.IGNORECASE)
    generic_paths = [
        r"(?i)(?:file:///)?[A-Za-z]:[\\/]Users[\\/][^\\/\s:]+[\\/]",
        r"(?i)(?:file:///)?/home/[^/\s:]+/",
        r"(?i)(?:file:///)?/Users/[^/\s:]+/",
    ]
    for pattern in generic_paths:
        result = re.sub(pattern, "<USER_PATH>/", result)
    patterns = [
        r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s]+",
        r"(?i)((?:token|password|secret|api[_-]?key)\s*[:=]\s*)[^\s,;]+",
        r"(?i)([?&](?:access_token|token|password|secret|api[_-]?key)=)[^&#\s]+",
        r"\bgh[pousr]_[A-Za-z0-9]{20,}\b",
        r"\bsk-[A-Za-z0-9_-]{16,}\b",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    ]
    for pattern in patterns:
        result = re.sub(pattern, lambda m: (m.group(1) if m.lastindex else "") + "<REDACTED>", result)
    return result


class RedactingLogStream:
    """A text stream that redacts every child-service write before persistence."""

    def __init__(self, path: Path, sensitive_paths: list[str | Path]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._stream = path.open("a", encoding="utf-8", buffering=1)
        self._sensitive_paths = sensitive_paths
        self.encoding = "utf-8"

    def write(self, value: str) -> int:
        text = str(value)
        self._stream.write(redact(text, self._sensitive_paths))
        return len(text)

    def flush(self) -> None:
        self._stream.flush()

    def close(self) -> None:
        self._stream.close()

    def isatty(self) -> bool:
        return False


def write_log(message: str, data_dir: Path | None = None) -> None:
    root = data_dir or app_data_dir()
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    sensitive_paths: list[str | Path] = [root]
    config = load_launcher_config(root / CONFIG_NAME)
    configured_project = config.get("project_dir")
    if isinstance(configured_project, str) and configured_project:
        sensitive_paths.append(configured_project)
    with (log_dir / "launcher.log").open("a", encoding="utf-8") as stream:
        stream.write(f"{stamp} {redact(message, sensitive_paths)}\n")


def find_free_port(host: str = LOOPBACK) -> int:
    if host != LOOPBACK:
        raise ValueError("ResearchTrace launcher only permits 127.0.0.1")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((LOOPBACK, int(port)))
            return True
        except OSError:
            return False


def process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes

    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == 259
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def http_json(url: str, *, method: str = "GET", token: str | None = None, timeout: float = 1.0) -> dict[str, Any] | None:
    headers = {"X-ResearchTrace-Token": token} if token else {}
    request = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None
            value = json.loads(response.read().decode("utf-8"))
            return value if isinstance(value, dict) else None
    except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError):
        return None


def healthy(port: int, timeout: float = 1.0) -> bool:
    return http_json(f"http://{LOOPBACK}:{port}{HEALTH_PATH}", timeout=timeout) is not None


def command_fingerprint(argv: list[str]) -> str:
    normalized = json.dumps([str(Path(argv[0]).resolve()), *argv[1:]], ensure_ascii=False)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def pipe_request(state: dict[str, Any], action: str) -> dict[str, Any] | None:
    try:
        pipe = str(state["pipe_name"])
        token = bytes.fromhex(str(state["token"]))
        if os.name == "nt":
            import ctypes

            if not ctypes.windll.kernel32.WaitNamedPipeW(pipe, int(CONTROL_TIMEOUT * 1000)):
                return None
        from multiprocessing.connection import Client

        connection = Client(pipe, family="AF_PIPE", authkey=token)
        try:
            connection.send({"action": action})
            result = connection.recv()
            return result if isinstance(result, dict) else None
        finally:
            connection.close()
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return None


def identity_matches(state: dict[str, Any]) -> bool:
    try:
        result = pipe_request(state, "identity")
        return bool(
            result
            and result.get("pid") == int(state["pid"])
            and result.get("command_fingerprint") == state.get("command_fingerprint")
            and result.get("version") == APP_VERSION
        )
    except (KeyError, TypeError, ValueError):
        return False


def reusable_state(state: dict[str, Any] | None) -> bool:
    if not state:
        return False
    try:
        return process_exists(int(state["pid"])) and healthy(int(state["port"])) and identity_matches(state)
    except (KeyError, TypeError, ValueError):
        return False


class StartupLock:
    def __init__(self, path: Path, timeout: float = 15.0) -> None:
        self.path = path
        self.timeout = timeout
        self.acquired = False

    def __enter__(self) -> "StartupLock":
        deadline = time.monotonic() + self.timeout
        self.path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(descriptor, str(os.getpid()).encode("ascii"))
                os.close(descriptor)
                self.acquired = True
                return self
            except FileExistsError:
                try:
                    owner = int(self.path.read_text(encoding="ascii").strip())
                except (OSError, ValueError):
                    owner = 0
                if not process_exists(owner):
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                    continue
                if time.monotonic() >= deadline:
                    raise TimeoutError("Another ResearchTrace launcher is still starting")
                time.sleep(0.2)

    def __exit__(self, *_: object) -> None:
        if self.acquired:
            try:
                self.path.unlink()
            except OSError:
                pass


def runtime_python(windowed: bool = False) -> Path:
    runtime = Path(__file__).resolve().parent.parent
    return runtime / ("pythonw.exe" if windowed else "python.exe")


def initialize_project(project: Path) -> None:
    project.mkdir(parents=True, exist_ok=True)
    if (project / ".researchtrace.toml").is_file() and (project / ".researchtrace").is_dir():
        return
    result = subprocess.run(
        [str(runtime_python()), "-m", "researchtrace.cli.app", "init", "--name", "Default Project", str(project)],
        cwd=str(project),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Project initialization failed ({result.returncode}): {result.stderr or result.stdout}")


def open_chinese_ui(port: int) -> None:
    webbrowser.open(f"http://{LOOPBACK}:{port}/?lang=zh-CN", new=2)


def launch(*, open_browser: bool | None = None) -> dict[str, Any]:
    data = app_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    state_path = data / STATE_NAME
    with StartupLock(data / LOCK_NAME):
        existing = read_state(state_path)
        if reusable_state(existing):
            if open_browser is not False:
                open_chinese_ui(int(existing["port"]))
            write_log("Reused the existing healthy ResearchTrace service", data)
            return existing
        if state_path.exists():
            state_path.unlink(missing_ok=True)

        config = load_launcher_config(data / CONFIG_NAME)
        project = Path(str(config["project_dir"])).expanduser().resolve()
        initialize_project(project)
        port = find_free_port()
        token = uuid.uuid4().hex
        pipe_name = rf"\\.\pipe\ResearchTrace-{token}"
        support = Path(__file__).resolve()
        server_log = data / "logs" / "server.log"
        args = [str(runtime_python(True)), str(support), "--serve", "--project", str(project), "--port", str(port), "--pipe-name", pipe_name, "--token", token, "--server-log", str(server_log)]
        # Python removes the executable from sys.argv; fingerprint the exact
        # command vector observed by the child control endpoint.
        fingerprint = command_fingerprint(args[1:])
        server_log.parent.mkdir(parents=True, exist_ok=True)
        flags = 0
        if os.name == "nt":
            flags = 0x00000008 | 0x00000200 | 0x08000000
        process = subprocess.Popen(args, cwd=str(project), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
        state = {
            "pid": process.pid,
            "port": port,
            "pipe_name": pipe_name,
            "project_dir": str(project),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "version": APP_VERSION,
            "token": token,
            "command_fingerprint": fingerprint,
        }
        atomic_write_json(state_path, state)
        deadline = time.monotonic() + START_TIMEOUT
        try:
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"ResearchTrace service exited during startup ({process.returncode})")
                if healthy(port) and identity_matches(state):
                    if open_browser is not False and config.get("open_browser", True):
                        open_chinese_ui(port)
                    write_log("ResearchTrace service started successfully", data)
                    return state
                time.sleep(0.25)
            raise TimeoutError("ResearchTrace did not become healthy within 45 seconds")
        except Exception:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            state_path.unlink(missing_ok=True)
            raise


def terminate_verified_process(pid: int) -> int:
    if os.name == "nt":
        result = subprocess.run(["taskkill.exe", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, timeout=10, check=False)
        return int(result.returncode)
    os.kill(pid, 15)
    return 0


def stop() -> dict[str, Any]:
    state_path = app_data_dir() / STATE_NAME
    state = read_state(state_path)
    if not state:
        state_path.unlink(missing_ok=True)
        return {"stopped": True, "already_stopped": True, "forced": False}
    pid = int(state.get("pid", 0))
    port = int(state.get("port", 0))
    if not process_exists(pid):
        state_path.unlink(missing_ok=True)
        return {"stopped": True, "stale_state": True, "forced": False}
    if not identity_matches(state):
        raise RuntimeError("Refusing to stop: recorded process identity could not be verified")
    result = pipe_request(state, "stop")
    if not result or not result.get("stopping"):
        raise RuntimeError("ResearchTrace graceful stop request was rejected")
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        if not process_exists(pid) and not healthy(port) and port_is_free(port):
            state_path.unlink(missing_ok=True)
            write_log("ResearchTrace service stopped gracefully")
            return {"stopped": True, "forced": False}
        time.sleep(0.2)
    if not identity_matches(state):
        raise RuntimeError("Refusing forced stop: process identity changed after timeout")
    exit_code = terminate_verified_process(pid)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and (process_exists(pid) or healthy(port) or not port_is_free(port)):
        time.sleep(0.2)
    success = not process_exists(pid) and not healthy(port) and port_is_free(port)
    if success:
        state_path.unlink(missing_ok=True)
    write_log(f"ResearchTrace forced stop completed: success={success}, taskkill_exit={exit_code}")
    if not success:
        raise RuntimeError("ResearchTrace process or port remained after bounded termination")
    return {"stopped": True, "forced": True, "taskkill_exit": exit_code}


def serve_pipe(pipe_name: str, token: str, stop_event: threading.Event) -> None:
    from multiprocessing.connection import Listener

    listener = Listener(pipe_name, family="AF_PIPE", authkey=bytes.fromhex(token))
    try:
        while not stop_event.is_set():
            connection = listener.accept()
            try:
                request = connection.recv()
                action = request.get("action") if isinstance(request, dict) else None
                if action == "identity":
                    connection.send({"pid": os.getpid(), "version": APP_VERSION, "command_fingerprint": command_fingerprint(sys.argv)})
                elif action == "stop":
                    connection.send({"stopping": True})
                    stop_event.set()
                else:
                    connection.send({"error": "invalid_action"})
            except (EOFError, OSError):
                pass
            finally:
                connection.close()
    finally:
        listener.close()


def serve(project: Path, port: int, pipe_name: str, token: str) -> int:
    if port <= 0 or not pipe_name.startswith(r"\\.\pipe\ResearchTrace-"):
        raise ValueError("Invalid server port or pipe")
    os.chdir(project)
    from researchtrace.api.app import create_app
    import uvicorn

    stop_event = threading.Event()
    control_thread = threading.Thread(target=serve_pipe, args=(pipe_name, token, stop_event), name="researchtrace-control-pipe", daemon=True)
    control_thread.start()
    config = uvicorn.Config(create_app(project), host=LOOPBACK, port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, name="researchtrace-server")
    server_thread.start()
    try:
        while server_thread.is_alive() and not stop_event.wait(0.2):
            pass
        if stop_event.is_set():
            server.should_exit = True
        server_thread.join(timeout=STOP_TIMEOUT)
        if server_thread.is_alive():
            server.force_exit = True
            server_thread.join(timeout=5)
        return 0 if not server_thread.is_alive() else 1
    finally:
        control_thread.join(timeout=3)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--pipe-name")
    parser.add_argument("--token")
    parser.add_argument("--server-log", type=Path)
    args = parser.parse_args(argv)
    if not args.serve or not args.project or not args.port or not args.pipe_name or not args.token:
        parser.error("--serve, --project, --port, --pipe-name, and --token are required")
    if not args.server_log:
        parser.error("--server-log is required")
    project = args.project.resolve()
    stream = RedactingLogStream(
        args.server_log.resolve(),
        [project, Path(__file__).resolve().parent.parent, app_data_dir(), tempfile.gettempdir()],
    )
    previous_stdout, previous_stderr = sys.stdout, sys.stderr
    sys.stdout = stream
    sys.stderr = stream
    try:
        return serve(project, args.port, args.pipe_name, args.token)
    except BaseException:
        traceback.print_exc(file=stream)
        return 1
    finally:
        sys.stdout, sys.stderr = previous_stdout, previous_stderr
        stream.close()


if __name__ == "__main__":
    raise SystemExit(main())
