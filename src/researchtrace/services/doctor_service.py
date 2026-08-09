"""Doctor service for checking project health."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from researchtrace.config.settings import find_project_root, load_config
from researchtrace.storage.database import create_engine_for_project

console = Console()


class DoctorService:
    """Checks project health and provides remediation advice."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.checks: list[dict[str, Any]] = []

    def run_checks(self, repair: bool = False) -> list[dict[str, Any]]:
        """Run all health checks."""
        self.checks = []
        self._check_project_discovery()
        self._check_configuration()
        self._check_database()
        self._check_write_permissions()
        self._check_object_store()
        self._check_stale_runs(repair)
        self._check_run_logs(repair)
        self._check_git()
        self._check_python()
        self._check_static_assets()
        return self.checks

    def _add_check(self, name: str, status: str, message: str) -> None:
        self.checks.append({"name": name, "status": status, "message": message})

    def _check_project_discovery(self) -> None:
        root = find_project_root()
        if root:
            self._add_check("Project discovery", "ok", f"Found at {root}")
        else:
            self._add_check("Project discovery", "error", "No project found. Run 'rtrace init'.")

    def _check_configuration(self) -> None:
        try:
            config_path = self.project_root / ".researchtrace.toml"
            if config_path.exists():
                config = load_config(self.project_root)
                self._add_check("Configuration", "ok", f"Valid config: {config.name}")
            else:
                self._add_check("Configuration", "warning", "No .researchtrace.toml found")
        except Exception as e:
            self._add_check("Configuration", "error", f"Invalid config: {e}")

    def _check_database(self) -> None:
        from sqlalchemy import text
        db_path = self.project_root / ".researchtrace" / "researchtrace.db"
        if db_path.exists():
            try:
                engine = create_engine_for_project(db_path)
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                engine.dispose()
                self._add_check("Database", "ok", "Database is accessible")
            except Exception as e:
                self._add_check("Database", "error", f"Database error: {e}")
        else:
            self._add_check("Database", "warning", "No database found. Run 'rtrace init'.")

    def _check_write_permissions(self) -> None:
        rt_dir = self.project_root / ".researchtrace"
        if rt_dir.exists():
            test_file = rt_dir / ".write_test"
            try:
                test_file.write_text("test")
                test_file.unlink()
                self._add_check("Write permissions", "ok", "Writable")
            except Exception:
                self._add_check("Write permissions", "error", "Cannot write to .researchtrace/")
        else:
            self._add_check("Write permissions", "warning", "No .researchtrace/ directory")

    def _check_object_store(self) -> None:
        store_dir = self.project_root / ".researchtrace" / "objects"
        if store_dir.exists():
            count = sum(1 for _ in store_dir.rglob("*") if _.is_file())
            self._add_check("Object store", "ok", f"{count} objects stored")
        else:
            self._add_check("Object store", "warning", "Object store directory missing")

    def _check_stale_runs(self, repair: bool) -> None:
        """Check for stale running records."""
        db_path = self.project_root / ".researchtrace" / "researchtrace.db"
        if not db_path.exists():
            return
        try:
            from sqlalchemy import text
            engine = create_engine_for_project(db_path)
            try:
                with engine.connect() as conn:
                    result = conn.execute(text("SELECT COUNT(*) FROM runs WHERE status = 'running'"))
                    count = result.scalar() or 0
                    if count > 0:
                        if repair:
                            # SAFETY: Do not auto-abandon without owner PID liveness check
                            self._add_check("Stale runs", "warning",
                                f"{count} run(s) marked as running. "
                                f"Owner-aware repair not yet implemented — manual review required. "
                                f"Use SQL to manually mark stale runs if confirmed dead.")
                        else:
                            self._add_check("Stale runs", "warning",
                                f"{count} run(s) still marked as running.")
                    else:
                        self._add_check("Stale runs", "ok", "No stale running records")
            finally:
                engine.dispose()
        except Exception as e:
            self._add_check("Stale runs", "warning", f"Could not check: {e}")

        # Check for stale temp logs
        self._check_temp_logs()

    def _check_temp_logs(self) -> None:
        """Check for stale temporary log files."""
        tmp_dir = self.project_root / ".researchtrace" / "tmp" / "logs"
        if not tmp_dir.exists():
            self._add_check("Temp logs", "ok", "No temp log directory")
            return

        tmp_files = list(tmp_dir.glob("*.log"))
        if not tmp_files:
            self._add_check("Temp logs", "ok", "No stale temp logs")
            return

        # Check if any temp logs belong to running runs
        db_path = self.project_root / ".researchtrace" / "researchtrace.db"
        running_count = 0
        if db_path.exists():
            try:
                from sqlalchemy import text
                engine = create_engine_for_project(db_path)
                try:
                    with engine.connect() as conn:
                        result = conn.execute(text("SELECT COUNT(*) FROM runs WHERE status = 'running'"))
                        running_count = result.scalar() or 0
                finally:
                    engine.dispose()
            except Exception as exc:
                self._add_check(
                    "Temp log database check",
                    "warning",
                    f"Could not determine whether temp logs belong to running runs: {exc}",
                )

        if running_count > 0:
            self._add_check("Temp logs", "warning",
                f"{len(tmp_files)} temp log(s) found. {running_count} run(s) still running — do not delete.")
        else:
            self._add_check("Temp logs", "warning",
                f"{len(tmp_files)} stale temp log(s) found. Safe to clean with 'rtrace doctor --repair'.")

    def _check_run_logs(self, repair: bool) -> None:
        """Report or explicitly recover ended runs with durable log evidence."""
        db_path = self.project_root / ".researchtrace" / "researchtrace.db"
        if not db_path.exists():
            return

        from datetime import datetime, timezone

        from researchtrace.domain.models import Artifact, Run, RunLog
        from researchtrace.storage.database import ProjectDatabase, get_session
        from researchtrace.storage.object_store import ObjectStore

        store = ObjectStore(self.project_root / ".researchtrace" / "objects")
        recoverable_states = {"writing", "finalizing", "failed"}
        cleanup_after_commit: list[tuple[str, Path]] = []
        recoverable_count = 0
        recovered_count = 0
        try:
            with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
                candidates = (
                    session.query(RunLog, Run)
                    .join(Run, Run.id == RunLog.run_id)
                    .filter(RunLog.state.in_(recoverable_states), Run.status != "running")
                    .all()
                )
                recoverable_count = len(candidates)
                if repair:
                    for run_log, run in candidates:
                        temp_path = (
                            Path(run_log.active_temp_path)
                            if run_log.active_temp_path
                            else None
                        )
                        checksum = run_log.object_checksum
                        if checksum and not store.exists(checksum):
                            checksum = None
                        if checksum is None and temp_path is not None and temp_path.is_file():
                            checksum = store.store(temp_path)
                        if checksum is None:
                            run_log.recovery_status = "repair_missing_evidence"
                            run_log.warning = "No recoverable temp file or object was found."
                            continue

                        object_path = str(
                            store._object_path(checksum).relative_to(store.root)
                        )
                        artifact = None
                        if run_log.artifact_id:
                            artifact = session.query(Artifact).filter(
                                Artifact.id == run_log.artifact_id
                            ).first()
                        if artifact is None:
                            size = (
                                temp_path.stat().st_size
                                if temp_path is not None and temp_path.is_file()
                                else store.retrieve(checksum).stat().st_size
                            )
                            artifact = Artifact(
                                checksum=checksum,
                                original_relative_path=f"<recovered-{run_log.stream}>",
                                object_store_path=object_path,
                                size_bytes=size,
                                mime_type="text/plain",
                                artifact_kind="log",
                                storage_mode="copied",
                            )
                            session.add(artifact)
                            session.flush()

                        run_log.object_checksum = checksum
                        run_log.object_store_path = object_path
                        run_log.artifact_id = artifact.id
                        run_log.state = "recovered"
                        run_log.finalized = True
                        run_log.finalized_at = datetime.now(timezone.utc)
                        run_log.recovery_status = "doctor_recovered"
                        run_log.warning = None
                        if run_log.stream == "stdout":
                            run.stdout_artifact_id = artifact.id
                        else:
                            run.stderr_artifact_id = artifact.id
                        if temp_path is not None and temp_path.is_file():
                            cleanup_after_commit.append((run_log.id, temp_path))
                        recovered_count += 1
                    session.flush()

            for _, temp_path in cleanup_after_commit:
                temp_path.unlink(missing_ok=True)
            if cleanup_after_commit:
                with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
                    recovered_ids = [run_log_id for run_log_id, _ in cleanup_after_commit]
                    (
                        session.query(RunLog)
                        .filter(
                            RunLog.id.in_(recovered_ids),
                            RunLog.state == "recovered",
                        )
                        .update(
                            {RunLog.active_temp_path: None},
                            synchronize_session=False,
                        )
                    )
        except Exception as exc:
            self._add_check("Run log recovery", "warning", f"Could not inspect logs: {exc}")
            return

        if recoverable_count == 0:
            self._add_check("Run log recovery", "ok", "No ended runs need log recovery")
        elif repair:
            self._add_check(
                "Run log recovery",
                "ok" if recovered_count == recoverable_count else "warning",
                f"Recovered {recovered_count} of {recoverable_count} ended run log(s)",
            )
        else:
            self._add_check(
                "Run log recovery",
                "warning",
                f"{recoverable_count} ended run log(s) can be reviewed with doctor --repair",
            )

    def _check_git(self) -> None:
        import subprocess
        try:
            result = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                self._add_check("Git", "ok", result.stdout.strip())
            else:
                self._add_check("Git", "warning", "Git not found")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            self._add_check("Git", "warning", "Git not found")

    def _check_python(self) -> None:
        import sys
        self._add_check("Python", "ok", f"{sys.version.split()[0]} ({sys.executable})")

    def _check_static_assets(self) -> None:
        static_dir = Path(__file__).parent.parent / "static"
        index = static_dir / "index.html"
        if not index.exists():
            self._add_check("Frontend assets", "warning", "No static assets bundled (frontend not built)")
            return

        content = index.read_text(encoding="utf-8", errors="replace")
        if "Frontend not built" in content:
            self._add_check("Frontend assets", "error", "Frontend is a placeholder page, not a real build")
            return

        assets_dir = static_dir / "assets"
        js_files = list(assets_dir.glob("*.js")) if assets_dir.exists() else []
        css_files = list(assets_dir.glob("*.css")) if assets_dir.exists() else []

        if not js_files:
            self._add_check("Frontend assets", "error", "No JS bundles found in static/assets/")
            return
        if not css_files:
            self._add_check("Frontend assets", "error", "No CSS bundles found in static/assets/")
            return

        self._add_check("Frontend assets", "ok", f"{len(js_files)} JS, {len(css_files)} CSS bundles")
