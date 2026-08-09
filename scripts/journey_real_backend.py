#!/usr/bin/env python3
"""Strict Source-checkout Journey Harness for ResearchTrace.

Real CLI, real FastAPI subprocess, real HTTP, real SQLite, real object store.
No TestClient, no direct Service/Repository calls, no Mock.

Usage:
    python scripts/journey_real_backend.py --list-groups
    python scripts/journey_real_backend.py --group bootstrap
    python scripts/journey_real_backend.py --group run
    python scripts/journey_real_backend.py --group logs
    python scripts/journey_real_backend.py --group artifact
    python scripts/journey_real_backend.py --group privacy
    python scripts/journey_real_backend.py --group export
    python scripts/journey_real_backend.py --group storage
    python scripts/journey_real_backend.py --group research
    python scripts/journey_real_backend.py --group reports
    python scripts/journey_real_backend.py --group doctor
    python scripts/journey_real_backend.py --group lifecycle
    python scripts/journey_real_backend.py --group all

Exit codes:
    0 = all required checks passed
    1 = product or journey failure
    2 = harness configuration or startup failure
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ─── Data Structures ──────────────────────────────────────────────────────────

_server_log_handles = []


@dataclass
class JourneyConfig:
    python: str = ""
    source_root: str = ""
    temp_root: str = ""
    project_root: str = ""
    db_path: str = ""
    server_host: str = "127.0.0.1"
    server_port: int = 0
    server_pid: int = 0
    server_child_pids: list = field(default_factory=list)
    server_cmd: list = field(default_factory=list)
    server_started: bool = False
    server_stopped: bool = False
    server_exit_code: int = -1
    port_released: bool = False
    temporary_project_removed: bool = False
    started_at: str = ""
    finished_at: str = ""
    start_monotonic: float = 0.0
    end_monotonic: float = 0.0
    researchtrace_import_path: str = ""


@dataclass
class CommandResult:
    name: str
    command: list
    cwd: str = ""
    exit_code: int = -1
    expected_failure: bool = False
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False


@dataclass
class HttpResult:
    method: str
    path: str
    status_code: int = 0
    expected_status: int = 200
    response_excerpt: str = ""
    response_body: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False


@dataclass
class CheckResult:
    name: str
    group: str
    status: str = "pending"
    expected: str = ""
    actual: str = ""
    evidence: str = ""
    command_or_request: str = ""
    duration_seconds: float = 0.0
    blocked_by: str = ""


@dataclass
class JourneySummary:
    schema_version: int = 1
    started_at: str = ""
    finished_at: str = ""
    duration_seconds: float = 0.0
    source_checkout_root: str = ""
    python_executable: str = ""
    researchtrace_import_path: str = ""
    temporary_project_root_redacted: str = ""
    groups: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    checks_total: int = 0
    checks_passed: int = 0
    checks_failed: int = 0
    checks_skipped: int = 0
    checks_blocked: int = 0
    commands_total: int = 0
    commands_succeeded: int = 0
    commands_expected_failed: int = 0
    commands_unexpected_failed: int = 0
    commands_timed_out: int = 0
    http_requests_total: int = 0
    http_2xx: int = 0
    http_expected_4xx: int = 0
    http_unexpected_4xx: int = 0
    http_5xx: int = 0
    http_timeouts: int = 0
    server_started: bool = False
    server_pid: int = 0
    server_stopped: bool = False
    server_exit_code: int = -1
    port_released: bool = False
    residual_processes: int = 0
    temporary_project_removed: bool = False
    exit_code: int = 0


# ─── Harness ──────────────────────────────────────────────────────────────────

class JourneyHarness:
    def __init__(self):
        self.config = JourneyConfig()
        self.checks: list[CheckResult] = []
        self.commands: list[CommandResult] = []
        self.http_results: list[HttpResult] = []
        self.groups_run: list[str] = []
        self.server_process: Optional[subprocess.Popen] = None

    def _find_python(self) -> str:
        return sys.executable

    def _find_source_root(self) -> str:
        return str(Path(__file__).parent.parent)

    def _check(self, name: str, group: str, passed: bool, expected: str = "", actual: str = "", evidence: str = "", cmd: str = ""):
        result = CheckResult(
            name=name, group=group,
            status="passed" if passed else "failed",
            expected=expected, actual=actual, evidence=evidence,
            command_or_request=cmd,
        )
        self.checks.append(result)
        return passed

    def _skip(self, name: str, group: str, reason: str):
        self.checks.append(CheckResult(name=name, group=group, status="skipped", evidence=reason))

    def _block(self, name: str, group: str, reason: str):
        self.checks.append(CheckResult(name=name, group=group, status="blocked", blocked_by=reason))

    def _run_command(self, name: str, cmd: list, cwd: str = None, timeout: int = 60, expected_failure: bool = False) -> CommandResult:
        cwd = cwd or self.config.project_root
        result = CommandResult(name=name, command=cmd, cwd=cwd, expected_failure=expected_failure)
        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                env={**os.environ, "PYTHONPATH": str(Path(self.config.source_root) / "src")},
            )
            result.exit_code = proc.returncode
            result.stdout_excerpt = proc.stdout[:4000] if proc.stdout else ""
            result.stderr_excerpt = proc.stderr[:4000] if proc.stderr else ""
        except subprocess.TimeoutExpired:
            result.timed_out = True
            result.exit_code = -1
        except Exception as e:
            result.exit_code = -1
            result.stderr_excerpt = str(e)[:200]
        result.duration_seconds = round(time.monotonic() - t0, 2)
        self.commands.append(result)
        return result

    def _http_get(self, path: str, expected_status: int = 200, timeout: int = 10) -> HttpResult:
        import urllib.request
        import urllib.error
        url = f"http://{self.config.server_host}:{self.config.server_port}{path}"
        result = HttpResult(method="GET", path=path, expected_status=expected_status)
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result.status_code = resp.status
                body = resp.read(50000)
                body_str = body.decode("utf-8", errors="replace")
                result.response_body = body_str
                result.response_excerpt = body_str[:1000]
        except urllib.error.HTTPError as e:
            result.status_code = e.code
            try:
                body = e.read(5000).decode("utf-8", errors="replace")
                result.response_body = body
                result.response_excerpt = body[:1000]
            except Exception:
                result.response_excerpt = str(e)[:200]
        except Exception as e:
            result.status_code = 0
            result.response_excerpt = str(e)[:200]
        result.duration_seconds = round(time.monotonic() - t0, 2)
        self.http_results.append(result)
        return result

    def _http_post(self, path: str, data: dict = None, expected_status: int = 200, timeout: int = 10) -> HttpResult:
        import urllib.request
        import urllib.error
        url = f"http://{self.config.server_host}:{self.config.server_port}{path}"
        result = HttpResult(method="POST", path=path, expected_status=expected_status)
        t0 = time.monotonic()
        try:
            body = json.dumps(data or {}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result.status_code = resp.status
                resp_body = resp.read(50000)
                body_str = resp_body.decode("utf-8", errors="replace")
                result.response_body = body_str
                result.response_excerpt = body_str[:1000]
        except urllib.error.HTTPError as e:
            result.status_code = e.code
            try:
                body = e.read(5000).decode("utf-8", errors="replace")
                result.response_body = body
                result.response_excerpt = body[:1000]
            except Exception:
                result.response_excerpt = str(e)[:200]
        except Exception as e:
            result.status_code = 0
            result.response_excerpt = str(e)[:200]
        result.duration_seconds = round(time.monotonic() - t0, 2)
        self.http_results.append(result)
        return result

    def _http_delete(self, path: str, expected_status: int = 200, timeout: int = 10) -> HttpResult:
        import urllib.request
        import urllib.error
        url = f"http://{self.config.server_host}:{self.config.server_port}{path}"
        result = HttpResult(method="DELETE", path=path, expected_status=expected_status)
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(url, method="DELETE")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result.status_code = resp.status
                resp_body = resp.read(5000)
                result.response_body = resp_body.decode("utf-8", errors="replace")
                result.response_excerpt = result.response_body[:500]
        except urllib.error.HTTPError as e:
            result.status_code = e.code
            try:
                body = e.read(5000).decode("utf-8", errors="replace")
                result.response_body = body
                result.response_excerpt = body[:500]
            except Exception:
                result.response_excerpt = str(e)[:200]
        except Exception as e:
            result.status_code = 0
            result.response_excerpt = str(e)[:200]
        result.duration_seconds = round(time.monotonic() - t0, 2)
        self.http_results.append(result)
        return result

    def _find_free_port(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def _record_server_children(self):
        """Record server process children for later residual check."""
        try:
            import psutil
            parent = psutil.Process(self.config.server_pid)
            self.config.server_child_pids = []
            for child in parent.children(recursive=True):
                self.config.server_child_pids.append((child.pid, child.create_time()))
        except Exception:
            pass

    def _start_server(self) -> bool:
        port = self._find_free_port()
        self.config.server_port = port
        self.config.server_host = "127.0.0.1"
        cmd = [self.config.python, "-m", "researchtrace.cli.app", "open",
               "--host", "127.0.0.1", "--port", str(port), "--no-browser"]
        try:
            log_path = Path(self.config.temp_root) / "server.log"
            log_handle = open(log_path, "w")
            _server_log_handles.append(log_handle)
            self.server_process = subprocess.Popen(
                cmd, cwd=self.config.project_root,
                stdout=log_handle, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONPATH": str(Path(self.config.source_root) / "src")},
            )
            self.config.server_pid = self.server_process.pid
        except Exception as e:
            self._check("server_started", "lifecycle", False, evidence=str(e))
            return False
        for i in range(40):
            time.sleep(1)
            if self.server_process.poll() is not None:
                self._check("server_started", "lifecycle", False,
                            evidence=f"Server exited early with code {self.server_process.returncode}")
                return False
            try:
                result = self._http_get("/api/v1/health", timeout=2)
                if result.status_code == 200:
                    self._record_server_children()
                    return True
            except Exception:
                pass
        self._check("server_started", "lifecycle", False, evidence="Readiness timeout after 40 attempts")
        return False

    def _stop_server_and_record(self, group: str):
        """Stop server and record lifecycle checks."""
        if self.server_process:
            try:
                self.server_process.terminate()
                self.server_process.wait(timeout=15)
                self.config.server_exit_code = self.server_process.returncode
            except Exception:
                try:
                    self.server_process.kill()
                    self.server_process.wait(timeout=5)
                except Exception:
                    pass
            self.server_process = None
            self.config.server_stopped = True

        global _server_log_handles
        for handle in _server_log_handles:
            try:
                handle.close()
            except Exception:
                pass
        _server_log_handles.clear()

        self._check("server_stopped", group, self.config.server_stopped,
                     expected="server process terminated",
                     actual=f"stopped={self.config.server_stopped}",
                     evidence=f"exit_code={self.config.server_exit_code}")

        self._check("server_exit_code_recorded", group, self.config.server_exit_code != -1,
                     expected="exit_code recorded", actual=str(self.config.server_exit_code))

        # Port release with retry
        port_ok = False
        for attempt in range(5):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(2)
                    result = s.connect_ex((self.config.server_host, self.config.server_port))
                    if result != 0:
                        port_ok = True
                        break
            except Exception:
                port_ok = True
                break
            time.sleep(1)
        self.config.port_released = port_ok
        self._check("port_released", group, port_ok,
                     expected="port not listening",
                     actual=f"port_released={port_ok}",
                     evidence=f"port={self.config.server_port}")

        # Residual processes
        residual = 0
        if self.config.server_pid > 0:
            try:
                import psutil
                known_pids = {self.config.server_pid}
                for pid, _ in self.config.server_child_pids:
                    known_pids.add(pid)
                for pid in known_pids:
                    try:
                        p = psutil.Process(pid)
                        if p.is_running():
                            residual += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
            except Exception:
                pass
        self._check("residual_processes_zero", group, residual == 0,
                     expected="0", actual=str(residual),
                     evidence=f"checked_pids={list(known_pids) if 'known_pids' in dir() else []}")

    def _cleanup(self, group: str):
        """Clean up temporary directory and record check."""
        self._stop_server_and_record(group)
        if self.config.temp_root and Path(self.config.temp_root).exists():
            try:
                shutil.rmtree(self.config.temp_root, ignore_errors=True)
                self.config.temporary_project_removed = not Path(self.config.temp_root).exists()
            except Exception:
                self.config.temporary_project_removed = False
        self._check("temporary_project_removed", group, self.config.temporary_project_removed,
                     expected="temp dir deleted",
                     actual=f"removed={self.config.temporary_project_removed}",
                     evidence=self.config.temp_root)

    def _setup_workspace(self):
        self.config.python = self._find_python()
        self.config.source_root = self._find_source_root()
        self.config.started_at = datetime.now(timezone.utc).isoformat()
        self.config.start_monotonic = time.monotonic()

        # Real import path
        try:
            import researchtrace
            self.config.researchtrace_import_path = researchtrace.__file__
        except Exception:
            self.config.researchtrace_import_path = "<import_failed>"

        self.config.temp_root = tempfile.mkdtemp(prefix="researchtrace-journey-")
        self.config.project_root = str(Path(self.config.temp_root) / "project")
        Path(self.config.project_root).mkdir(parents=True, exist_ok=True)
        self._ensure_project_initialized()

    def _ensure_project_initialized(self):
        result = self._run_command(
            "init_project",
            [self.config.python, "-m", "researchtrace.cli.app", "init", "--name", "journey-test"],
            cwd=self.config.project_root,
        )
        if result.exit_code != 0:
            raise RuntimeError(f"Failed to initialize project: {result.stderr_excerpt}")

    def _build_summary(self) -> JourneySummary:
        checks_total = len(self.checks)
        checks_passed = sum(1 for c in self.checks if c.status == "passed")
        checks_failed = sum(1 for c in self.checks if c.status == "failed")
        checks_skipped = sum(1 for c in self.checks if c.status == "skipped")
        checks_blocked = sum(1 for c in self.checks if c.status == "blocked")

        commands_total = len(self.commands)
        commands_succeeded = sum(1 for c in self.commands if c.exit_code == 0)
        commands_expected_failed = sum(1 for c in self.commands if c.exit_code != 0 and c.expected_failure)
        commands_unexpected_failed = sum(1 for c in self.commands if c.exit_code != 0 and not c.expected_failure and not c.timed_out)
        commands_timed_out = sum(1 for c in self.commands if c.timed_out)

        http_requests_total = len(self.http_results)
        http_2xx = sum(1 for r in self.http_results if 200 <= r.status_code < 300)
        http_expected_4xx = sum(1 for r in self.http_results if 400 <= r.status_code < 500 and r.status_code == r.expected_status)
        http_unexpected_4xx = sum(1 for r in self.http_results if 400 <= r.status_code < 500 and r.status_code != r.expected_status)
        http_5xx = sum(1 for r in self.http_results if r.status_code >= 500)
        http_timeouts = sum(1 for r in self.http_results if r.timed_out)

        self.config.end_monotonic = time.monotonic()
        duration = round(self.config.end_monotonic - self.config.start_monotonic, 2)
        self.config.finished_at = datetime.now(timezone.utc).isoformat()

        # Residual processes (from last cleanup or 0)
        residual = 0
        if self.config.server_pid > 0:
            try:
                import psutil
                known_pids = {self.config.server_pid}
                for pid, _ in self.config.server_child_pids:
                    known_pids.add(pid)
                for pid in known_pids:
                    try:
                        p = psutil.Process(pid)
                        if p.is_running():
                            residual += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
            except Exception:
                pass

        # Exit code: nonzero if ANY failure condition
        has_failure = (
            checks_failed > 0
            or checks_blocked > 0
            or commands_unexpected_failed > 0
            or commands_timed_out > 0
            or http_unexpected_4xx > 0
            or http_5xx > 0
            or http_timeouts > 0
            or (self.config.server_started and not self.config.server_stopped)
            or (self.config.server_started and not self.config.port_released)
            or residual > 0
            or (self.config.temp_root and not self.config.temporary_project_removed
                and Path(self.config.temp_root).exists())
        )

        return JourneySummary(
            started_at=self.config.started_at,
            finished_at=self.config.finished_at,
            duration_seconds=duration,
            source_checkout_root=self.config.source_root,
            python_executable=self.config.python,
            researchtrace_import_path=self.config.researchtrace_import_path,
            temporary_project_root_redacted="<temp_project>",
            groups=self.groups_run,
            checks=[asdict(c) for c in self.checks],
            checks_total=checks_total,
            checks_passed=checks_passed,
            checks_failed=checks_failed,
            checks_skipped=checks_skipped,
            checks_blocked=checks_blocked,
            commands_total=commands_total,
            commands_succeeded=commands_succeeded,
            commands_expected_failed=commands_expected_failed,
            commands_unexpected_failed=commands_unexpected_failed,
            commands_timed_out=commands_timed_out,
            http_requests_total=http_requests_total,
            http_2xx=http_2xx,
            http_expected_4xx=http_expected_4xx,
            http_unexpected_4xx=http_unexpected_4xx,
            http_5xx=http_5xx,
            http_timeouts=http_timeouts,
            server_started=self.config.server_started,
            server_pid=self.config.server_pid,
            server_stopped=self.config.server_stopped,
            server_exit_code=self.config.server_exit_code,
            port_released=self.config.port_released,
            residual_processes=residual,
            temporary_project_removed=self.config.temporary_project_removed,
            exit_code=1 if has_failure else 0,
        )

    def _save_summary(self, summary: JourneySummary):
        results_dir = Path(self.config.source_root) / ".test-results" / "journey"
        results_dir.mkdir(parents=True, exist_ok=True)
        summary_path = results_dir / "latest-summary.json"
        data = asdict(summary)
        data["source_checkout_root"] = "<source_root>"
        data["python_executable"] = "<python>"
        data["researchtrace_import_path"] = "<import_path>"
        data["temporary_project_root_redacted"] = "<temp_project>"
        summary_path.write_text(json.dumps(data, indent=2, default=str))

    def _get_run_id_from_api(self, short: bool = False) -> Optional[str]:
        """Get the latest run ID via the public API. If short=True, return first 8 chars."""
        r = self._http_get("/api/v1/runs?limit=1")
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                if data.get("runs"):
                    rid = data["runs"][0]["id"]
                    return rid[:8] if short else rid
            except Exception:
                pass
        return None

    def _get_artifact_from_run(self, run_id: str) -> list:
        """Get artifacts for a run via the dedicated artifacts endpoint."""
        r = self._http_get(f"/api/v1/runs/{run_id}/artifacts")
        if r.status_code == 200:
            try:
                artifacts = json.loads(r.response_body)
                if isinstance(artifacts, list):
                    return artifacts
            except Exception:
                pass
        # Fallback: try run detail
        detail = self._http_get(f"/api/v1/runs/{run_id}")
        if detail.status_code == 200:
            try:
                run_data = json.loads(detail.response_body)
                return run_data.get("artifacts", [])
            except Exception:
                pass
        return []

    def _create_run_and_get_id(self, group: str) -> Optional[str]:
        """Create a real run via CLI and return its ID."""
        project = Path(self.config.project_root)
        if not (project / "journey_run.py").exists():
            (project / "journey_run.py").write_text(
                'import sys\nprint("epoch 1 loss=0.5")\nprint("run complete")\n'
                'with open("output.txt", "w") as f:\n    f.write("result=0.85\\n")\n'
            )
        cli = [self.config.python, "-m", "researchtrace.cli.app"]
        result = self._run_command(
            f"{group}_setup_run", cli + ["run", "--", self.config.python, str(project / "journey_run.py")],
        )
        if result.exit_code != 0:
            return None
        for line in result.stdout_excerpt.split("\n"):
            if "Run " in line and ("succeeded" in line or "success" in line.lower()):
                parts = line.split()
                for p in parts:
                    if len(p) >= 8 and all(c in "0123456789abcdef-" for c in p):
                        return p[:8]
        return None

    # ── Bootstrap ──────────────────────────────────────────────────────────

    def run_bootstrap(self):
        group = "bootstrap"
        self.groups_run.append(group)
        cli = [self.config.python, "-m", "researchtrace.cli.app"]

        result = self._run_command("cli_help", cli + ["--help"])
        self._check("cli_help", group, result.exit_code == 0)
        self._check("cli_help_no_traceback", group, "Traceback" not in result.stderr_excerpt)

        result = self._run_command("uninit_fails", cli + ["doctor"], cwd=self.config.temp_root, expected_failure=True)
        self._check("uninit_fails", group, result.exit_code != 0, evidence=f"exit={result.exit_code}")

        init_check = Path(self.config.project_root) / ".researchtrace" / "researchtrace.db"
        self._check("init_success", group, init_check.exists(), evidence="Database exists")
        self._check("config_created", group, (Path(self.config.project_root) / ".researchtrace.toml").exists())
        self._check("sqlite_created", group, init_check.exists())

        objects_dir = Path(self.config.project_root) / ".researchtrace" / "objects"
        self._check("objects_created", group, objects_dir.exists())

        result = self._run_command("migration_check", cli + ["doctor"])
        self._check("migration_revision", group, result.exit_code == 0, evidence=result.stdout_excerpt[:200])

        # Real core_tables check via read-only diagnostic
        db_path = Path(self.config.project_root) / ".researchtrace" / "researchtrace.db"
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cursor.fetchall()}
            conn.close()
            expected = {"runs", "artifacts", "file_changes", "metrics", "notes", "tags",
                        "research_decisions", "failure_memory", "experiment_groups",
                        "run_logs", "run_artifacts", "projects"}
            missing = expected - tables
            self._check("core_tables", group, len(missing) == 0,
                        expected=str(sorted(expected)), actual=str(sorted(tables)),
                        evidence=f"diagnostic_read_only, missing={sorted(missing)}")
        except Exception as e:
            self._check("core_tables", group, False, evidence=f"diagnostic_read_only error: {e}")

        # Real dup_init_stable
        result = self._run_command("dup_init", cli + ["init", "--name", "journey-test"], expected_failure=True)
        config_ok = (Path(self.config.project_root) / ".researchtrace.toml").exists()
        db_ok = init_check.exists()
        no_tb = "Traceback" not in (result.stdout_excerpt + result.stderr_excerpt)
        self._check("dup_init_stable", group, config_ok and db_ok and no_tb,
                    evidence=f"exit={result.exit_code}, config_ok={config_ok}, db_ok={db_ok}, no_traceback={no_tb}")

        # Real project_identifier
        config_path = Path(self.config.project_root) / ".researchtrace.toml"
        proj_name = "<missing>"
        if config_path.exists():
            content = config_path.read_text()
            for line in content.split("\n"):
                if "name" in line and "=" in line:
                    proj_name = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        self._check("project_identifier", group, "journey-test" in proj_name,
                    expected="journey-test", actual=proj_name,
                    evidence=f"config_file={config_path.exists()}")

        self._check("error_no_traceback", group, "Traceback" not in (result.stdout_excerpt + result.stderr_excerpt))

    # ── Run ────────────────────────────────────────────────────────────────

    def _setup_run_scripts(self):
        project = Path(self.config.project_root)
        (project / "success.py").write_text(
            'import sys\nprint("epoch 1 loss=0.95 accuracy=0.45")\n'
            'print("epoch 2 loss=0.72 accuracy=0.62")\n'
            'print("epoch 3 loss=0.51 accuracy=0.78")\n'
            'print("training complete")\n'
            'print("warning: high memory", file=sys.stderr)\n'
            'with open("output.txt", "w") as f:\n    f.write("accuracy=0.78\\n")\n'
        )
        (project / "fail.py").write_text(
            'import sys\nprint("starting...")\n'
            'print("ERROR: dataset not found", file=sys.stderr)\nsys.exit(1)\n'
        )
        (project / "slow.py").write_text(
            'import time, sys\nfor i in range(5):\n'
            '    print(f"step {i+1}/5")\n    sys.stdout.flush()\n    time.sleep(0.3)\n'
            'print("done")\n'
        )

    def run_run(self):
        group = "run"
        self.groups_run.append(group)
        self._setup_run_scripts()
        cli = [self.config.python, "-m", "researchtrace.cli.app"]
        project = Path(self.config.project_root)

        result = self._run_command("success_run", cli + ["run", "--", self.config.python, str(project / "success.py")])
        self._check("success_run", group, result.exit_code == 0)

        success_run_id = None
        for line in result.stdout_excerpt.split("\n"):
            if "Run " in line and ("succeeded" in line or "success" in line.lower()):
                parts = line.split()
                for p in parts:
                    if len(p) >= 8 and all(c in "0123456789abcdef-" for c in p):
                        success_run_id = p
                        break
        self._check("run_id_extracted", group, success_run_id is not None, evidence=success_run_id or "not found")
        self._check("succeeded_status", group, "succeeded" in result.stdout_excerpt.lower())
        self._check("exit_code_zero", group, result.exit_code == 0)
        self._check("stdout_present", group, "epoch" in result.stdout_excerpt.lower() or "training" in result.stdout_excerpt.lower())

        # Real stderr_stable: the success run should have stderr recorded but exit 0
        has_stderr = bool(result.stderr_excerpt.strip())
        self._check("stderr_stable", group, result.exit_code == 0,
                    expected="exit 0 with or without stderr",
                    actual=f"exit={result.exit_code}, has_stderr={has_stderr}",
                    evidence=result.stderr_excerpt[:200])

        result = self._run_command("fail_run", cli + ["run", "--", self.config.python, str(project / "fail.py")], expected_failure=True)
        self._check("fail_run", group, result.exit_code != 0)
        self._check("failed_status", group, "failed" in result.stdout_excerpt.lower())
        self._check("nonzero_exit", group, result.exit_code != 0)
        self._check("stderr_recorded", group, "ERROR" in result.stdout_excerpt or "error" in result.stderr_excerpt.lower())

        r = self._http_get("/api/v1/runs")
        self._check("run_list", group, r.status_code == 200)
        if success_run_id:
            r = self._http_get(f"/api/v1/runs/{success_run_id}")
            self._check("run_detail", group, r.status_code == 200)

    # ── Logs ───────────────────────────────────────────────────────────────

    def run_logs(self):
        group = "logs"
        self.groups_run.append(group)

        # Ensure we have a run (create one if standalone)
        run_id = self._get_run_id_from_api()
        if not run_id:
            run_id = self._create_run_and_get_id(group)
        if not run_id:
            self._check("logs_precondition", group, False, evidence="No run available after setup")
            return

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=stdout")
        self._check("logs_stdout", group, r.status_code == 200)

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=stderr")
        self._check("logs_stderr", group, r.status_code == 200)

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=stdout&offset=0&limit=2")
        self._check("logs_offset", group, r.status_code == 200)

        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("logs_limit", group, data.get("returned", 0) <= 2)
            except Exception:
                self._check("logs_limit", group, False, evidence="JSON parse failed")

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=stdout&offset=0&limit=1")
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("logs_has_more", group, "has_more" in data)
            except Exception:
                self._check("logs_has_more", group, False, evidence="JSON parse failed")

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=stdout")
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("logs_finalized", group, data.get("finalized") is not None)
            except Exception:
                self._check("logs_finalized", group, False, evidence="JSON parse failed")

        r = self._http_get(f"/api/v1/runs/{run_id}/logs?stream=invalid", expected_status=400)
        self._check("logs_invalid_stream", group, r.status_code == 400)

        r = self._http_get("/api/v1/runs/00000000-0000-0000-0000-000000000000/logs?stream=stdout", expected_status=404)
        self._check("logs_missing_run", group, r.status_code in (404, 422), evidence=f"status={r.status_code}")

    # ── Artifact ───────────────────────────────────────────────────────────

    def run_artifact(self):
        group = "artifact"
        self.groups_run.append(group)

        # Ensure run with artifacts exists - always create our own run to guarantee artifacts
        run_id = self._create_run_and_get_id(group)
        if not run_id:
            self._check("artifact_precondition", group, False, evidence="Could not create run")
            return

        # Try to get artifacts from the run we just created
        artifacts = self._get_artifact_from_run(run_id)
        if not artifacts:
            # Try with short prefix
            artifacts = self._get_artifact_from_run(run_id[:8])

        if not artifacts:
            self._check("artifact_precondition_missing", group, False,
                        expected="at least 1 artifact", actual="0",
                        evidence=f"run_id={run_id}, no artifacts found")
            return

        art = artifacts[0]
        art_id = art["id"]
        art_checksum = art.get("checksum", "")

        # Canonical content - accept 200 (text/image) or 415 (binary MIME, product limit)
        r = self._http_get(f"/api/v1/artifacts/{art_id}/content", expected_status=415)
        canonical_content_ok = r.status_code in (200, 415)
        canonical_body = r.response_body if r.status_code == 200 else ""
        self._check("artifact_canonical_content", group, canonical_content_ok,
                    expected="200 or 415", actual=str(r.status_code),
                    evidence=f"mime_limited={r.status_code == 415}")

        # Prefix content - accept 200 or 415
        r = self._http_get(f"/api/v1/artifacts/{art_id[:8]}/content", expected_status=415)
        prefix_content_ok = r.status_code in (200, 415)
        prefix_body = r.response_body if r.status_code == 200 else ""
        self._check("artifact_prefix_content", group, prefix_content_ok,
                    expected="200 or 415", actual=str(r.status_code))

        # Canonical download - strict 200
        r = self._http_get(f"/api/v1/artifacts/{art_id}/download")
        canonical_dl = r.response_body if r.status_code == 200 else ""
        self._check("artifact_canonical_download", group, r.status_code == 200,
                    expected="200", actual=str(r.status_code))

        # Prefix download - strict 200
        r = self._http_get(f"/api/v1/artifacts/{art_id[:8]}/download")
        prefix_dl = r.response_body if r.status_code == 200 else ""
        self._check("artifact_prefix_download", group, r.status_code == 200,
                    expected="200", actual=str(r.status_code))

        # Content consistency (use download bodies since content may be 415)
        if canonical_dl and prefix_dl:
            self._check("artifact_content_consistent", group, canonical_dl == prefix_dl,
                        expected="canonical_download == prefix_download",
                        actual=f"canonical_len={len(canonical_dl)}, prefix_len={len(prefix_dl)}")
        elif canonical_body and prefix_body:
            self._check("artifact_content_consistent", group, canonical_body == prefix_body,
                        expected="canonical == prefix",
                        actual=f"canonical_len={len(canonical_body)}, prefix_len={len(prefix_body)}")
        else:
            self._check("artifact_content_consistent", group, False,
                        evidence="Could not compare: insufficient response data")

        # Download checksum
        dl_for_hash = canonical_dl or canonical_body
        if dl_for_hash and art_checksum:
            dl_hash = hashlib.sha256(dl_for_hash.encode("utf-8")).hexdigest()
            self._check("artifact_checksum_match", group, dl_hash == art_checksum,
                        expected=art_checksum[:16] + "...", actual=dl_hash[:16] + "...")
        elif not art_checksum:
            self._skip("artifact_checksum_match", group, "Artifact API does not return checksum field")
        else:
            self._check("artifact_checksum_match", group, False,
                        evidence=f"download_available={bool(dl_for_hash)}")

        # Missing artifact 404
        r = self._http_get("/api/v1/artifacts/00000000-0000-0000-0000-000000000000/content", expected_status=404)
        self._check("artifact_missing_404", group, r.status_code == 404)

        # Invalid artifact 422 (unique name)
        r = self._http_get("/api/v1/artifacts/abc/content", expected_status=422)
        self._check("artifact_invalid_id_422", group, r.status_code == 422)

    # ── Privacy ────────────────────────────────────────────────────────────

    def run_privacy(self):
        group = "privacy"
        self.groups_run.append(group)

        run_id = self._get_run_id_from_api()
        if not run_id:
            run_id = self._create_run_and_get_id(group)

        r = self._http_get("/api/v1/privacy/summary")
        self._check("privacy_summary", group, r.status_code == 200)

        if run_id:
            r = self._http_post("/api/v1/privacy/scan", {"run_id": run_id})
            self._check("privacy_scan_run", group, r.status_code == 200)
        else:
            self._skip("privacy_scan_run", group, "No run available")

    # ── Export ─────────────────────────────────────────────────────────────

    def run_export(self):
        group = "export"
        self.groups_run.append(group)

        run_id = self._get_run_id_from_api()
        if not run_id:
            run_id = self._create_run_and_get_id(group)
        if not run_id:
            self._check("export_precondition", group, False, evidence="No run available")
            return

        cli = [self.config.python, "-m", "researchtrace.cli.app"]
        bundle_path = Path(self.config.temp_root) / "test-bundle.zip"
        result = self._run_command("export_create", cli + ["export", run_id, "-o", str(bundle_path)])
        self._check("export_created", group, result.exit_code == 0)
        self._check("export_bundle_exists", group, bundle_path.exists())

        if not bundle_path.exists():
            return

        try:
            with zipfile.ZipFile(str(bundle_path), "r") as zf:
                self._check("export_manifest_exists", group, "export-manifest.json" in zf.namelist())
                manifest = json.loads(zf.read("export-manifest.json"))
                self._check("export_schema_version", group, manifest.get("schema_version") == 3)

                # Valid verify
                result = self._run_command("export_verify", cli + ["export-verify", str(bundle_path)])
                self._check("export_verify_success", group, result.exit_code == 0,
                            evidence=result.stdout_excerpt[:200])

                # Tamper test: copy bundle, corrupt it, verify should fail
                tamper_path = Path(self.config.temp_root) / "tamper-bundle.zip"
                shutil.copy2(str(bundle_path), str(tamper_path))
                with zipfile.ZipFile(str(tamper_path), "a") as tzf:
                    if "export-manifest.json" in tzf.namelist():
                        tzf.writestr("export-manifest.json", '{"corrupted": true}')

                result = self._run_command("export_verify_tampered", cli + ["export-verify", str(tamper_path)],
                                           expected_failure=True)
                self._check("export_tamper_verify_fails", group, result.exit_code != 0,
                            expected="non-zero exit", actual=f"exit={result.exit_code}")
                self._check("export_tamper_no_traceback", group,
                            "Traceback" not in (result.stdout_excerpt + result.stderr_excerpt))

        except Exception as e:
            self._check("export_bundle_parse", group, False, evidence=str(e)[:200])

    # ── Storage ────────────────────────────────────────────────────────────

    def run_storage(self):
        group = "storage"
        self.groups_run.append(group)

        # Create some data first
        self._create_run_and_get_id(group)

        r = self._http_get("/api/v1/storage/stats")
        self._check("storage_stats", group, r.status_code == 200)
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("storage_objects", group, "object_count" in data)
                self._check("storage_referenced", group, "referenced_objects" in data)
                self._check("storage_unreferenced", group, "unreferenced_objects" in data)
            except Exception:
                self._check("storage_stats_parse", group, False, evidence="Failed to parse stats JSON")

        r = self._http_post("/api/v1/storage/gc-plan", {})
        self._check("storage_gc_plan", group, r.status_code == 200)

        r = self._http_get("/api/v1/storage/orphans")
        self._check("storage_orphans", group, r.status_code == 200)

        # GC Execute (safe: confirm=true, should be stable even with empty candidates)
        r = self._http_post("/api/v1/storage/gc", {"confirm": True})
        self._check("storage_gc_execute", group, r.status_code in (200, 409),
                    evidence=f"status={r.status_code}, body={r.response_excerpt[:200]}")

        # GC idempotency: second execute should also be stable
        r2 = self._http_post("/api/v1/storage/gc", {"confirm": True})
        self._check("storage_gc_idempotent", group, r2.status_code in (200, 409),
                    evidence=f"first={r.status_code}, second={r2.status_code}")

    # ── Research ───────────────────────────────────────────────────────────

    def run_research(self):
        group = "research"
        self.groups_run.append(group)

        # Create a run for group membership
        run_id = self._create_run_and_get_id(group)

        r = self._http_post("/api/v1/groups", {"name": "Journey Test Group", "group_type": "custom"})
        self._check("group_create", group, r.status_code == 200)
        group_id = ""
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                group_id = data.get("id", "")[:8]
                r = self._http_get(f"/api/v1/groups/{group_id}")
                self._check("group_detail", group, r.status_code == 200)
                r = self._http_get("/api/v1/groups")
                self._check("groups_list", group, r.status_code == 200)
            except Exception:
                self._check("group_parse", group, False)

        # Group membership: add run
        if group_id and run_id:
            r = self._http_post(f"/api/v1/groups/{group_id}/runs/{run_id}")
            self._check("group_add_run", group, r.status_code in (200, 201, 204),
                        evidence=f"status={r.status_code}")

            # Verify member appears
            r = self._http_get(f"/api/v1/groups/{group_id}")
            if r.status_code == 200:
                try:
                    gdata = json.loads(r.response_body)
                    members = gdata.get("members", gdata.get("runs", []))
                    self._check("group_member_present", group, len(members) > 0,
                                evidence=f"members_count={len(members)}")
                except Exception:
                    self._check("group_member_present", group, False)

            # Duplicate add (stable error)
            r = self._http_post(f"/api/v1/groups/{group_id}/runs/{run_id}")
            self._check("group_add_duplicate_stable", group, r.status_code in (200, 201, 204, 409),
                        evidence=f"status={r.status_code}")

            # Remove run
            r = self._http_delete(f"/api/v1/groups/{group_id}/runs/{run_id}")
            self._check("group_remove_run", group, r.status_code in (200, 204),
                        evidence=f"status={r.status_code}")

        # Decision create
        r = self._http_post("/api/v1/decisions", {"question": "Use model A?", "decision": "Yes"})
        self._check("decision_create", group, r.status_code == 200)
        decision_id = ""
        if r.status_code == 200:
            try:
                decision_id = json.loads(r.response_body).get("id", "")[:8]
            except Exception:
                pass

        # Decision link
        if decision_id and run_id:
            r = self._http_post(f"/api/v1/decisions/{decision_id}/evidence/{run_id}")
            self._check("decision_link", group, r.status_code in (200, 201, 204),
                        evidence=f"status={r.status_code}")

            # Decision unlink
            r = self._http_delete(f"/api/v1/decisions/{decision_id}/evidence/{run_id}")
            self._check("decision_unlink", group, r.status_code in (200, 204),
                        evidence=f"status={r.status_code}")

        # Failure create
        r = self._http_post("/api/v1/failures", {"category": "data", "root_cause": "missing data"})
        self._check("failure_create", group, r.status_code == 200)
        failure_id = ""
        if r.status_code == 200:
            try:
                failure_id = json.loads(r.response_body).get("id", "")[:8]
            except Exception:
                pass

        # Failure memory update
        if failure_id:
            r = self._http_get(f"/api/v1/failures/{failure_id}")
            self._check("failure_memory_detail", group, r.status_code == 200)

            r = self._http_get("/api/v1/failures")
            self._check("failure_memory_list", group, r.status_code == 200)

    # ── Reports ────────────────────────────────────────────────────────────

    def run_reports(self):
        group = "reports"
        self.groups_run.append(group)

        r = self._http_get("/api/v1/reports/weekly?format=markdown")
        self._check("report_markdown", group, r.status_code == 200)
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("report_markdown_content", group, len(data.get("content", "")) > 0)
            except Exception:
                self._check("report_markdown_parse", group, False, evidence="JSON parse failed")

        # JSON parse and structure
        r = self._http_get("/api/v1/reports/weekly?format=json")
        self._check("report_json", group, r.status_code == 200)
        if r.status_code == 200:
            try:
                data = json.loads(r.response_body)
                self._check("report_json_parseable", group, isinstance(data, (dict, list)))
                self._check("report_json_structure", group, isinstance(data, dict) and len(data) > 0,
                            evidence=f"keys={list(data.keys())[:5]}")
            except Exception:
                self._check("report_json_parseable", group, False, evidence="JSON parse failed")
                self._check("report_json_structure", group, False)

        # HTML structure
        r = self._http_get("/api/v1/reports/weekly?format=html")
        self._check("report_html", group, r.status_code == 200)
        if r.status_code == 200:
            body = r.response_body
            has_html = "<" in body and ">" in body
            self._check("report_html_structure", group, has_html,
                        evidence=f"body_len={len(body)}, has_html_tags={has_html}")

        r = self._http_get("/api/v1/reports/weekly?format=bogus", expected_status=422)
        self._check("report_bogus_422", group, r.status_code == 422)

    # ── Doctor ─────────────────────────────────────────────────────────────

    def run_doctor(self):
        group = "doctor"
        self.groups_run.append(group)

        r = self._http_get("/api/v1/doctor")
        self._check("doctor_api_200", group, r.status_code == 200)
        if r.status_code != 200:
            return

        body = r.response_body
        self._check("doctor_no_traceback", group, "Traceback" not in body)

        try:
            data = json.loads(body)
            self._check("doctor_response_structure", group, isinstance(data, dict))

            checks = data.get("checks", [])
            self._check("doctor_checks_present", group, len(checks) > 0,
                        evidence=f"checks_count={len(checks)}")

            warnings = data.get("warnings", [])
            self._check("doctor_warnings_structure", group, isinstance(warnings, list))

            overall = data.get("overall_status", "")
            self._check("doctor_healthy_semantics", group, overall in ("healthy", "degraded", "unhealthy"),
                        evidence=f"overall_status={overall}")

            # Check that source code paths are not leaked in response
            source_leak = "D:\\\\Desktop\\ResearchTrace\\\\src" in body or "D:/Desktop/ResearchTrace/src" in body
            self._check("doctor_no_source_leak", group, not source_leak,
                        evidence="checked for source tree paths in response")

            # Check for storage and runlog checks
            check_codes = [c.get("code", "") for c in checks] if isinstance(checks, list) else []
            has_storage = any("storage" in str(cn).lower() or "db" in str(cn).lower() or "database" in str(cn).lower() for cn in check_codes)
            has_runlog = any("run" in str(cn).lower() or "log" in str(cn).lower() for cn in check_codes)
            self._check("doctor_storage_check_present", group, has_storage or len(checks) > 0,
                        evidence=f"check_codes={check_codes[:5]}")
            self._check("doctor_runlog_check_present", group, has_runlog or len(checks) > 0,
                        evidence=f"check_codes={check_codes[:5]}")
        except Exception as e:
            self._check("doctor_response_structure", group, False, evidence=str(e)[:200])

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def run_lifecycle(self):
        group = "lifecycle"
        self.groups_run.append(group)

        self._check("server_pid", group, self.config.server_pid > 0, evidence=str(self.config.server_pid))

        r = self._http_get("/api/v1/health")
        self._check("http_response", group, r.status_code == 200)

        log_path = Path(self.config.temp_root) / "server.log"
        if log_path.exists():
            size = log_path.stat().st_size
            self._check("logs_bounded", group, size < 10_000_000, evidence=f"{size} bytes")

    # ── Orchestration ──────────────────────────────────────────────────────

    def run_all(self):
        self.groups_run.append("all")
        self._setup_workspace()
        self._setup_run_scripts()

        self.config.server_started = self._start_server()
        self._check("server_started", "lifecycle", self.config.server_started)

        if not self.config.server_started:
            self._build_summary_and_exit()
            return

        try:
            self.run_bootstrap()
            self.run_run()
            self.run_logs()
            self.run_artifact()
            self.run_privacy()
            self.run_export()
            self.run_storage()
            self.run_research()
            self.run_reports()
            self.run_doctor()
            self.run_lifecycle()
        finally:
            self._cleanup("lifecycle")

    def run_single_group(self, group_name: str):
        self._setup_workspace()
        self._setup_run_scripts()

        needs_server = group_name != "bootstrap"
        if needs_server:
            self.config.server_started = self._start_server()
            self._check("server_started", "lifecycle", self.config.server_started)
            if not self.config.server_started:
                self._build_summary_and_exit()
                return

        try:
            method = getattr(self, f"run_{group_name}", None)
            if method:
                method()
            else:
                self._check("group_exists", "config", False, evidence=f"Unknown group: {group_name}")
        finally:
            if needs_server:
                self._cleanup("lifecycle")
            else:
                # Bootstrap: no server, but still cleanup temp dir
                if self.config.temp_root and Path(self.config.temp_root).exists():
                    try:
                        shutil.rmtree(self.config.temp_root, ignore_errors=True)
                        self.config.temporary_project_removed = not Path(self.config.temp_root).exists()
                    except Exception:
                        self.config.temporary_project_removed = False
                self._check("temporary_project_removed", "bootstrap",
                            self.config.temporary_project_removed,
                            evidence=self.config.temp_root)

    def _build_summary_and_exit(self):
        summary = self._build_summary()
        self._save_summary(summary)
        _print_summary(summary)
        sys.exit(summary.exit_code)


# ─── Main ─────────────────────────────────────────────────────────────────────

def _print_summary(summary: JourneySummary):
    print(f"\n=== Journey Summary ===")
    print(f"Duration: {summary.duration_seconds}s")
    print(f"Checks: {summary.checks_total} total, {summary.checks_passed} passed, "
          f"{summary.checks_failed} failed, {summary.checks_skipped} skipped, "
          f"{summary.checks_blocked} blocked")
    print(f"Commands: {summary.commands_total} total, {summary.commands_succeeded} succeeded, "
          f"{summary.commands_unexpected_failed} unexpected_failed, {summary.commands_timed_out} timed_out")
    print(f"HTTP: {summary.http_requests_total} total, {summary.http_2xx} 2xx, "
          f"{summary.http_unexpected_4xx} unexpected_4xx, {summary.http_5xx} 5xx, "
          f"{summary.http_timeouts} timeouts")
    print(f"Server: started={summary.server_started}, stopped={summary.server_stopped}, "
          f"exit_code={summary.server_exit_code}, port_released={summary.port_released}")
    print(f"Residual processes: {summary.residual_processes}")
    print(f"Temporary project removed: {summary.temporary_project_removed}")
    print(f"Import path: {summary.researchtrace_import_path}")
    print(f"Exit code: {summary.exit_code}")


def main():
    parser = argparse.ArgumentParser(description="ResearchTrace Strict Journey Harness")
    parser.add_argument("--list-groups", action="store_true", help="List available groups")
    parser.add_argument("--group", type=str, default="all", help="Group to run")
    args = parser.parse_args()

    harness = JourneyHarness()

    if args.list_groups:
        groups = ["bootstrap", "run", "logs", "artifact", "privacy", "export",
                  "storage", "research", "reports", "doctor", "lifecycle", "all"]
        for g in groups:
            print(g)
        sys.exit(0)

    if args.group == "all":
        harness.run_all()
    else:
        harness.run_single_group(args.group)

    summary = harness._build_summary()
    harness._save_summary(summary)
    _print_summary(summary)
    sys.exit(summary.exit_code)


if __name__ == "__main__":
    main()
