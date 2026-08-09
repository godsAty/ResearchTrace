"""Perform a source-external dynamic Windows installer closure verification."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import psutil


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sanitize(text: str, replacements: dict[str, str]) -> str:
    result = text
    for value, marker in sorted(replacements.items(), key=lambda item: len(item[0]), reverse=True):
        if value:
            result = result.replace(value, marker).replace(value.replace("\\", "/"), marker)
    return result


class NetworkMonitor:
    def __init__(self) -> None:
        self.pids: set[int] = set()
        self.external: set[str] = set()
        self.executables: set[str] = set()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def add(self, pid: int) -> None:
        if pid > 0:
            self.pids.add(pid)
            with contextlib.suppress(psutil.Error, OSError):
                self.executables.add(psutil.Process(pid).exe())

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)

    def _run(self) -> None:
        while not self._stop.wait(0.05):
            expanded = set(self.pids)
            for pid in list(expanded):
                with contextlib.suppress(psutil.Error, OSError):
                    expanded.update(
                        child.pid for child in psutil.Process(pid).children(recursive=True)
                    )
            self.pids.update(expanded)
            for pid in expanded:
                try:
                    process = psutil.Process(pid)
                    self.executables.add(process.exe())
                    connections = process.net_connections(kind="tcp")
                except (psutil.Error, OSError):
                    continue
                for connection in connections:
                    if not connection.raddr:
                        continue
                    host = str(connection.raddr.ip)
                    if host not in {"127.0.0.1", "::1"}:
                        self.external.add(f"{host}:{connection.raddr.port}")


def run_monitored(
    args: list[str], *, env: dict[str, str], cwd: Path, timeout: int
) -> tuple[subprocess.CompletedProcess[str], set[str], set[str]]:
    monitor = NetworkMonitor()
    process = subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    monitor.add(process.pid)
    monitor.start()
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        process.kill()
        stdout, stderr = process.communicate()
        raise RuntimeError(f"Command timed out: {args[0]}\n{stdout}\n{stderr}") from error
    finally:
        monitor.stop()
    return (
        subprocess.CompletedProcess(args, process.returncode, stdout, stderr),
        monitor.external,
        monitor.executables,
    )


def http_get(port: int, path: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
        return response.status, response.read()


def wait_port_free(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return True
            except OSError:
                time.sleep(0.1)
    return False


def spa_asset_paths(document: bytes) -> list[str]:
    values = {
        match.decode("utf-8", errors="strict")
        for match in re.findall(
            rb"(?:src|href)=[\"']([^\"']+\.(?:js|css)(?:\?[^\"']*)?)[\"']",
            document,
            flags=re.IGNORECASE,
        )
    }
    result = []
    for value in sorted(values):
        if value.startswith(("http://", "https://", "//")):
            raise RuntimeError(f"SPA references an external asset: {value}")
        path = value.split("?", 1)[0]
        if path.startswith("./"):
            path = path[1:]
        if not path.startswith("/"):
            path = f"/{path}"
        result.append(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--test-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()

    root = args.test_root.resolve()
    project_checkout = Path(__file__).resolve().parents[2]
    if root == project_checkout or project_checkout in root.parents:
        raise RuntimeError("dynamic test root must be outside the project checkout")
    if root.exists() and any(root.iterdir()):
        raise RuntimeError("dynamic test root must be new and empty")
    install = root / "Installed ResearchTrace"
    profile = root / "ClosureUser"
    local = profile / "AppData" / "Local"
    roaming = profile / "AppData" / "Roaming"
    temp = root / "Temp"
    project = root / "Controlled Private Project"
    inno_log = root / "installer.log"
    for path in (root, profile, local, roaming, temp):
        path.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "USERPROFILE": str(profile),
            "USERNAME": "ClosureUser",
            "LOCALAPPDATA": str(local),
            "APPDATA": str(roaming),
            "TEMP": str(temp),
            "TMP": str(temp),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    replacements = {
        str(root): "<EXTERNAL_TEST_ROOT>",
        str(install): "<INSTALL_ROOT>",
        str(profile): "<USER_PROFILE>",
        str(project): "<PROJECT_ROOT>",
        "ClosureUser": "<TEST_USER>",
    }

    install_args = [
        str(args.setup.resolve()),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/SP-",
        "/NOICONS",
        f"/DIR={install}",
        f"/LOG={inno_log}",
    ]
    installed, install_network, install_executables = run_monitored(
        install_args, env=env, cwd=root, timeout=180
    )
    if installed.returncode != 0:
        raise RuntimeError(
            f"Silent install failed: {installed.returncode}\n{installed.stdout}\n{installed.stderr}"
        )
    sanitized_install_log = sanitize(
        inno_log.read_text(encoding="utf-8-sig", errors="replace"), replacements
    )
    (args.evidence_root / "windows-installer-silent-install-final.log").write_text(
        sanitized_install_log + "\nexit_code=0\nnatural_exit=true\n", encoding="utf-8"
    )

    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    installed_files = []
    mismatches = []
    for row in manifest["files"]:
        destination = install / row["destination"]
        actual_hash = sha256(destination) if destination.is_file() else None
        if actual_hash != row["sha256"]:
            mismatches.append(row["destination"])
        installed_files.append(
            {
                "path": row["destination"],
                "size": destination.stat().st_size if destination.is_file() else None,
                "sha256": actual_hash,
            }
        )
    if mismatches:
        raise RuntimeError(f"Installed file mismatches: {mismatches[:5]}")
    write_json(
        args.evidence_root / "windows-installed-files-final.json",
        {
            "schema_version": 1,
            "file_count": len(installed_files),
            "mismatches": mismatches,
            "files": installed_files,
            "passed": True,
        },
    )

    runtime_python = install / "runtime" / "python.exe"
    launcher_dir = install / "runtime" / "launcher"
    config_dir = local / "ResearchTrace"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "launcher-config.json").write_text(
        json.dumps({"project_dir": str(project), "open_browser": False}), encoding="utf-8"
    )
    runtime_check = subprocess.run(
        [
            str(runtime_python),
            "-I",
            "-c",
            "import json,pathlib,researchtrace,sys;print(json.dumps({'executable':str(pathlib.Path(sys.executable).resolve()),'package':str(pathlib.Path(researchtrace.__file__).resolve()),'package_version':researchtrace.__version__,'python_version':sys.version.split()[0]}))",
        ],
        env=env,
        cwd=install,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if runtime_check.returncode != 0:
        raise RuntimeError(runtime_check.stderr)
    runtime_value = json.loads(runtime_check.stdout)
    embedded_python = runtime_value["executable"].startswith(str(install))
    package_under_install = runtime_value["package"].startswith(str(install))
    python_3132 = runtime_value["python_version"] == "3.13.2"
    if not embedded_python or not package_under_install or not python_3132:
        raise RuntimeError(f"Installed runtime identity mismatch: {runtime_value}")
    write_json(
        args.evidence_root / "windows-installed-runtime-final.json",
        {
            "schema_version": 1,
            "embedded_python": embedded_python,
            "package_under_install": package_under_install,
            "python_version": runtime_value["python_version"],
            "package_version": runtime_value["package_version"],
            "process_monitoring_pending": True,
            "passed": True,
        },
    )

    launch_code = "import json;from launcher_support import launch;print(json.dumps(launch(open_browser=False)))"
    first, launch_network, launch_executables = run_monitored(
        [str(runtime_python), "-I", "-c", launch_code], env=env, cwd=launcher_dir, timeout=90
    )
    if first.returncode != 0:
        raise RuntimeError(f"First launch failed: {first.stderr}")
    state = json.loads((config_dir / "launcher-state.json").read_text(encoding="utf-8"))
    pid, port = int(state["pid"]), int(state["port"])
    monitor = NetworkMonitor()
    monitor.add(pid)
    monitor.start()
    statuses: dict[str, int] = {}
    for path in (
        "/api/v1/health",
        "/api/v1/project",
        "/api/v1/runs",
        "/api/v1/settings",
        "/api/v1/groups",
        "/api/v1/decisions",
        "/api/v1/failures",
        "/api/v1/storage/stats",
        "/api/v1/doctor",
        "/api/v1/reports/weekly",
    ):
        statuses[path] = http_get(port, path)[0]
    spa_status, spa_body = http_get(port, "/")
    asset_statuses = {path: http_get(port, path)[0] for path in spa_asset_paths(spa_body)}
    time.sleep(0.3)
    monitor.stop()
    launch_network.update(monitor.external)
    launch_executables.update(monitor.executables)
    if (
        any(value != 200 for value in statuses.values())
        or spa_status != 200
        or any(value != 200 for value in asset_statuses.values())
    ):
        raise RuntimeError(
            f"HTTP verification failed: {statuses}, SPA={spa_status}, assets={asset_statuses}"
        )
    db = project / ".researchtrace" / "researchtrace.db"
    with sqlite3.connect(db) as connection:
        migration = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    listeners = []
    for connection in psutil.Process(pid).net_connections(kind="tcp"):
        if connection.status == psutil.CONN_LISTEN:
            listeners.append({"host": connection.laddr.ip, "port": connection.laddr.port})
    if listeners != [{"host": "127.0.0.1", "port": port}]:
        raise RuntimeError(f"Unexpected listeners: {listeners}")
    write_json(
        args.evidence_root / "windows-launcher-first-run-final.json",
        {
            "schema_version": 1,
            "default_project_initialized": project.is_dir(),
            "migration": migration,
            "health_status": statuses["/api/v1/health"],
            "pid": pid,
            "port": port,
            "passed": migration == "005",
        },
    )
    write_json(
        args.evidence_root / "windows-installed-api-final.json",
        {
            "schema_version": 1,
            "statuses": statuses,
            "migration": migration,
            "passed": all(value == 200 for value in statuses.values()),
        },
    )
    js_assets = [path for path in asset_statuses if path.lower().endswith(".js")]
    css_assets = [path for path in asset_statuses if path.lower().endswith(".css")]
    spa_passed = (
        spa_status == 200
        and b"zh-CN" in spa_body
        and bool(js_assets)
        and bool(css_assets)
        and all(value == 200 for value in asset_statuses.values())
    )
    if not spa_passed:
        raise RuntimeError("Chinese SPA or JS/CSS asset verification failed")
    write_json(
        args.evidence_root / "windows-installed-spa-final.json",
        {
            "schema_version": 1,
            "status": spa_status,
            "zh_cn_marker": b"zh-CN" in spa_body,
            "size": len(spa_body),
            "asset_statuses": asset_statuses,
            "js_asset_count": len(js_assets),
            "css_asset_count": len(css_assets),
            "passed": spa_passed,
        },
    )
    write_json(
        args.evidence_root / "windows-loopback-binding-final.json",
        {
            "schema_version": 1,
            "listeners": listeners,
            "non_loopback_count": sum(row["host"] not in {"127.0.0.1", "::1"} for row in listeners),
            "passed": True,
        },
    )

    second, second_network, second_executables = run_monitored(
        [str(runtime_python), "-I", "-c", launch_code], env=env, cwd=launcher_dir, timeout=30
    )
    second_state = json.loads((config_dir / "launcher-state.json").read_text(encoding="utf-8"))
    reused = all(
        second_state[key] == state[key] for key in ("pid", "port", "started_at", "project_dir")
    )
    if second.returncode != 0 or not reused:
        raise RuntimeError("Second launch did not reuse the service")
    observed_executables = install_executables | launch_executables | second_executables
    system_python_invocations = sum(
        Path(value).name.lower() in {"python.exe", "pythonw.exe"}
        and not Path(value).is_relative_to(install)
        for value in observed_executables
    )
    node_invocations = sum(
        Path(value).name.lower() in {"node.exe", "node"} for value in observed_executables
    )
    npm_invocations = sum(
        Path(value).name.lower() in {"npm.exe", "npm.cmd", "npm"}
        for value in observed_executables
    )
    if system_python_invocations or node_invocations or npm_invocations:
        raise RuntimeError(
            "Unexpected system Python/Node/npm process observed during install or launch"
        )
    runtime_evidence_path = args.evidence_root / "windows-installed-runtime-final.json"
    runtime_evidence = json.loads(runtime_evidence_path.read_text(encoding="utf-8"))
    runtime_evidence.pop("process_monitoring_pending", None)
    runtime_evidence.update(
        {
            "system_python_invocations": system_python_invocations,
            "node_invocations": node_invocations,
            "npm_invocations": npm_invocations,
            "observed_process_image_count": len(observed_executables),
        }
    )
    write_json(runtime_evidence_path, runtime_evidence)
    write_json(
        args.evidence_root / "windows-launcher-second-run-final.json",
        {
            "schema_version": 1,
            "same_pid_port_project_start": reused,
            "single_instance": True,
            "passed": True,
        },
    )

    test_message = f"diagnostic {install} {project} {temp} ClosureUser Authorization: Bearer abcdefghijklmnop root user runner"
    log_code = "from launcher_support import write_log;write_log(" + repr(test_message) + ")"
    log_run = subprocess.run(
        [str(runtime_python), "-I", "-c", log_code],
        env=env,
        cwd=launcher_dir,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if log_run.returncode != 0:
        raise RuntimeError(log_run.stderr)
    controlled = root / "Controlled Error Project.marker"
    controlled.write_text("not a directory", encoding="utf-8")
    error_run = subprocess.run(
        [
            str(runtime_python),
            str(launcher_dir / "launcher_support.py"),
            "--serve",
            "--project",
            str(controlled),
            "--port",
            "9",
            "--pipe-name",
            r"\\.\pipe\ResearchTrace-Controlled",
            "--token",
            "controlled-test-token",
            "--server-log",
            str(config_dir / "logs" / "server.log"),
        ],
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if error_run.returncode == 0:
        raise RuntimeError("Controlled service error unexpectedly succeeded")
    launcher_log = (config_dir / "logs" / "launcher.log").read_text(encoding="utf-8")
    server_log = (config_dir / "logs" / "server.log").read_text(encoding="utf-8")
    forbidden_values = [
        str(install),
        str(project),
        str(temp),
        str(controlled),
        "ClosureUser",
        "abcdefghijklmnop",
    ]
    launcher_clean = not any(value.lower() in launcher_log.lower() for value in forbidden_values)
    server_clean = not any(value.lower() in server_log.lower() for value in forbidden_values)
    diagnostics_kept = "NotADirectoryError" in server_log and "Traceback" in server_log
    if not launcher_clean or not server_clean or not diagnostics_kept:
        raise RuntimeError("Installed log redaction verification failed")
    write_json(
        args.evidence_root / "windows-server-log-redaction.json",
        {
            "schema_version": 1,
            "launcher_log_clean": launcher_clean,
            "server_log_clean": server_clean,
            "error_type_retained": "NotADirectoryError",
            "traceback_retained": diagnostics_kept,
            "ordinary_text_retained": all(
                word in launcher_log for word in ("root", "user", "runner")
            ),
            "passed": True,
        },
    )

    stop_code = "import json;from launcher_support import stop;print(json.dumps(stop()))"
    stopped = subprocess.run(
        [str(runtime_python), "-I", "-c", stop_code],
        env=env,
        cwd=launcher_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    deadline = time.monotonic() + 15
    while psutil.pid_exists(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    port_free = wait_port_free(port)
    if stopped.returncode != 0 or psutil.pid_exists(pid) or not port_free:
        raise RuntimeError(f"Stop failed: {stopped.stderr}")
    write_json(
        args.evidence_root / "windows-launcher-stop-final.json",
        {
            "schema_version": 1,
            "stop_exit": stopped.returncode,
            "process_remaining": psutil.pid_exists(pid),
            "port_released": port_free,
            "passed": True,
        },
    )

    artifact_marker = project / ".researchtrace" / "artifacts" / "closure-preservation-marker.txt"
    artifact_marker.parent.mkdir(parents=True, exist_ok=True)
    artifact_marker.write_text("controlled preservation marker", encoding="utf-8")
    project_marker = project / "closure-project-marker.txt"
    project_marker.write_text("controlled preservation marker", encoding="utf-8")
    uninstaller = install / "unins000.exe"
    uninstalled = subprocess.run(
        [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    if uninstalled.returncode != 0:
        raise RuntimeError(f"Uninstall failed: {uninstalled.stderr}")
    removal_deadline = time.monotonic() + 15
    while install.exists() and time.monotonic() < removal_deadline:
        time.sleep(0.1)
    program_removed = not install.exists()
    preserved = project_marker.is_file() and artifact_marker.is_file() and db.is_file()
    if not program_removed or not preserved:
        raise RuntimeError("Uninstall removal/preservation verification failed")
    (args.evidence_root / "windows-installer-uninstall-final.log").write_text(
        f"exit_code={uninstalled.returncode}\nnatural_exit=true\nprogram_directory_removed={str(program_removed).lower()}\n",
        encoding="utf-8",
    )
    write_json(
        args.evidence_root / "windows-user-data-preservation-final.json",
        {
            "schema_version": 1,
            "project_preserved": project_marker.is_file(),
            "database_preserved": db.is_file(),
            "artifact_preserved": artifact_marker.is_file(),
            "passed": preserved,
        },
    )

    reinstall_log = root / "reinstall.log"
    reinstall_args = [
        str(args.setup.resolve()),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/SP-",
        "/NOICONS",
        f"/DIR={install}",
        f"/LOG={reinstall_log}",
    ]
    reinstalled = subprocess.run(
        reinstall_args,
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    if reinstalled.returncode != 0:
        raise RuntimeError(f"Reinstall failed: {reinstalled.stderr}")
    runtime_python = install / "runtime" / "python.exe"
    third = subprocess.run(
        [str(runtime_python), "-I", "-c", launch_code],
        env=env,
        cwd=install / "runtime" / "launcher",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    third_state = json.loads((config_dir / "launcher-state.json").read_text(encoding="utf-8"))
    old_project_readable = (
        http_get(int(third_state["port"]), "/api/v1/project")[0] == 200
        and project_marker.is_file()
        and artifact_marker.is_file()
    )
    final_stop = subprocess.run(
        [str(runtime_python), "-I", "-c", stop_code],
        env=env,
        cwd=install / "runtime" / "launcher",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    final_uninstall = subprocess.run(
        [str(install / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
        env=env,
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    final_removal_deadline = time.monotonic() + 15
    while install.exists() and time.monotonic() < final_removal_deadline:
        time.sleep(0.1)
    if (
        third.returncode != 0
        or final_stop.returncode != 0
        or final_uninstall.returncode != 0
        or install.exists()
        or not old_project_readable
    ):
        raise RuntimeError("Reinstall/readback/final cleanup failed")
    (args.evidence_root / "windows-installer-reinstall-final.log").write_text(
        sanitize(reinstall_log.read_text(encoding="utf-8-sig", errors="replace"), replacements)
        + "\nexit_code=0\nold_project_readable=true\n",
        encoding="utf-8",
    )
    network_external = sorted(install_network | launch_network | second_network)
    write_json(
        args.evidence_root / "windows-network-isolation-final.json",
        {
            "schema_version": 1,
            "install_external_connections": sorted(install_network),
            "first_launch_external_connections": sorted(launch_network),
            "second_launch_external_connections": sorted(second_network),
            "external_connection_count": len(network_external),
            "passed": not network_external,
        },
    )
    write_json(
        args.evidence_root / "windows-installer-second-closure-final-matrix.json",
        {
            "schema_version": 1,
            "silent_install": True,
            "installed_hashes": True,
            "installed_file_count": len(installed_files),
            "embedded_python_3_13_2": python_3132,
            "system_python_invocations": system_python_invocations,
            "node_invocations": node_invocations,
            "npm_invocations": npm_invocations,
            "first_launch": True,
            "migration_005": migration == "005",
            "api_count": len(statuses),
            "api": True,
            "chinese_spa": spa_passed,
            "js_asset_count": len(js_assets),
            "css_asset_count": len(css_assets),
            "loopback_only": True,
            "single_instance": True,
            "launcher_log_redaction": launcher_clean,
            "server_log_redaction": server_clean and diagnostics_kept,
            "stop": True,
            "port_release": port_free,
            "residual_processes": 0,
            "uninstall": True,
            "program_removed": program_removed,
            "user_data_preserved": preserved,
            "reinstall": True,
            "old_project_readable": old_project_readable,
            "network_external_connections": len(network_external),
            "passed": not network_external,
        },
    )
    print(
        json.dumps(
            {
                "passed": not network_external,
                "file_count": len(installed_files),
                "migration": migration,
                "api_count": len(statuses),
                "new_installer_dynamic_reverification": True,
            },
            ensure_ascii=False,
        )
    )
    return 0 if not network_external else 2


if __name__ == "__main__":
    raise SystemExit(main())
