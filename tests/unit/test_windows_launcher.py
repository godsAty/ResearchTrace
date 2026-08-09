"""Unit tests for the Windows launcher without touching unrelated processes."""

from __future__ import annotations

import importlib.util
import json
import socket
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "launcher_support.py"
SPEC = importlib.util.spec_from_file_location("launcher_support_test", MODULE_PATH)
assert SPEC and SPEC.loader
launcher = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = launcher
SPEC.loader.exec_module(launcher)


def test_default_user_data_and_project_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    local = tmp_path / "Local"
    profile = tmp_path / "Profile"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("USERPROFILE", str(profile))
    assert launcher.app_data_dir() == local / "ResearchTrace"
    assert launcher.default_project_dir() == profile / "Documents" / "ResearchTrace Projects" / "Default Project"


def test_config_read_and_corrupt_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "User"))
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"project_dir": "X:/Project", "open_browser": False}), encoding="utf-8")
    assert launcher.load_launcher_config(path)["project_dir"] == "X:/Project"
    assert launcher.load_launcher_config(path)["open_browser"] is False
    path.write_text("{broken", encoding="utf-8")
    assert launcher.load_launcher_config(path) == launcher.default_config()


def test_free_port_is_loopback_and_skips_occupied() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind((launcher.LOOPBACK, 0))
        port = occupied.getsockname()[1]
        assert launcher.port_is_free(port) is False
        selected = launcher.find_free_port()
        assert selected != port
        assert launcher.port_is_free(selected) is True
    with pytest.raises(ValueError, match="127.0.0.1"):
        launcher.find_free_port("0.0.0.0")


def test_atomic_state_write(tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    launcher.atomic_write_json(state, {"pid": 123, "port": 456})
    assert launcher.read_state(state) == {"pid": 123, "port": 456}
    assert list(tmp_path.glob("*.tmp")) == []


def test_reusable_state_requires_pid_health_and_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"pid": 10, "port": 20}
    monkeypatch.setattr(launcher, "process_exists", lambda pid: pid == 10)
    monkeypatch.setattr(launcher, "healthy", lambda port: port == 20)
    monkeypatch.setattr(launcher, "identity_matches", lambda value: value is state)
    assert launcher.reusable_state(state) is True
    monkeypatch.setattr(launcher, "process_exists", lambda pid: False)
    assert launcher.reusable_state(state) is False


def test_stale_pid_state_is_removed_without_termination(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    state = tmp_path / launcher.STATE_NAME
    launcher.atomic_write_json(state, {"pid": 999, "port": 1234})
    monkeypatch.setattr(launcher, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(launcher, "process_exists", lambda pid: False)
    monkeypatch.setattr(launcher, "terminate_verified_process", lambda pid: pytest.fail("must not terminate"))
    assert launcher.stop()["stale_state"] is True
    assert not state.exists()


def test_stop_refuses_unverified_target(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    launcher.atomic_write_json(tmp_path / launcher.STATE_NAME, {"pid": 77, "port": 88})
    monkeypatch.setattr(launcher, "app_data_dir", lambda: tmp_path)
    monkeypatch.setattr(launcher, "process_exists", lambda pid: True)
    monkeypatch.setattr(launcher, "identity_matches", lambda state: False)
    monkeypatch.setattr(launcher, "terminate_verified_process", lambda pid: pytest.fail("must not terminate"))
    with pytest.raises(RuntimeError, match="identity"):
        launcher.stop()


def test_redaction_covers_paths_usernames_and_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Alice"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Alice" / "AppData" / "Local"))
    monkeypatch.setenv("USERNAME", "Alice")
    source = f"{tmp_path / 'Alice'} token=secret123 Authorization: Bearer abcdef sk-abcdefghijklmnop"
    result = launcher.redact(source)
    assert "Alice" not in result
    assert "secret123" not in result
    assert "abcdef" not in result
    assert "sk-abcdefghijklmnop" not in result
    assert "<REDACTED>" in result


def test_redaction_covers_dynamic_paths_stack_traces_and_query_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USERPROFILE", r"C:\Users\Alice")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\Alice\AppData\Local")
    monkeypatch.setenv("USERNAME", "Alice")
    custom = r"D:\Experiments\SecretProject"
    install = r"C:\Program Files\ResearchTrace"
    source = (
        f'Traceback File "{custom}\\broken.py", line 7\n'
        f'{install}\\runtime\\python.exe C:\\Windows\\Temp\\trace.txt '
        'https://127.0.0.1/?token=this-is-a-test-token&lang=zh-CN '
        'Authorization: Bearer abcdefghijklmnop root user runner runtime Users'
    )
    result = launcher.redact(source, [custom, install, r"C:\Windows\Temp"])
    assert custom not in result
    assert install not in result
    assert r"C:\Windows\Temp" not in result
    assert "this-is-a-test-token" not in result
    assert "abcdefghijklmnop" not in result
    assert "Traceback" in result and "line 7" in result
    assert "root user runner runtime Users" in result


def test_server_log_stream_redacts_before_write(tmp_path: Path) -> None:
    log = tmp_path / "server.log"
    secret_project = r"D:\Experiments\SecretProject"
    stream = launcher.RedactingLogStream(log, [secret_project])
    stream.write(f'ValueError from File "{secret_project}\\service.py", line 9\n')
    stream.close()
    content = log.read_text(encoding="utf-8")
    assert secret_project not in content
    assert "ValueError" in content and "service.py" in content and "line 9" in content


def test_write_log_uses_configured_project_as_sensitive_path(tmp_path: Path) -> None:
    data = tmp_path / "data"
    project = tmp_path / "Configured Secret Project"
    data.mkdir()
    (data / launcher.CONFIG_NAME).write_text(json.dumps({"project_dir": str(project), "open_browser": False}), encoding="utf-8")
    launcher.write_log(f"failure under {project}", data)
    content = (data / "logs" / "launcher.log").read_text(encoding="utf-8")
    assert str(project) not in content
    assert "failure under" in content


def test_command_fingerprint_is_deterministic(tmp_path: Path) -> None:
    argv = [str(tmp_path / "pythonw.exe"), "support.py", "--serve"]
    assert launcher.command_fingerprint(argv) == launcher.command_fingerprint(list(argv))


def test_termination_is_targeted_only(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    class Result:
        returncode = 0
    monkeypatch.setattr(launcher.os, "name", "nt")
    monkeypatch.setattr(launcher.subprocess, "run", lambda args, **kwargs: calls.append(args) or Result())
    assert launcher.terminate_verified_process(4321) == 0
    assert calls == [["taskkill.exe", "/PID", "4321", "/T", "/F"]]
    assert all("python" not in item.lower() for item in calls[0])
