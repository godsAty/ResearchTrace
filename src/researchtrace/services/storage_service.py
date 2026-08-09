"""Storage management service for ResearchTrace.

Provides unified storage statistics, garbage collection, vacuum,
and orphan detection. CLI and API must call this service rather
than implementing their own logic.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.object_store import ObjectStore
from researchtrace.storage.repositories import (
    ArtifactRepository,
    ProjectRepository,
    RunRepository,
)

SCHEMA_VERSION = 1


class StorageService:
    """Unified storage management service."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.db_path = project_root / ".researchtrace" / "researchtrace.db"
        self.store = ObjectStore(project_root / ".researchtrace" / "objects")

    # ── Stats ──────────────────────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        """Collect comprehensive storage statistics.

        Returns a formal DTO with all required fields.
        """
        result: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "project_root": str(self.project_root),
            "project_name": None,
            "db_path": str(self.db_path),
            "db_size_bytes": self.db_path.stat().st_size if self.db_path.exists() else 0,
            "object_count": 0,
            "total_size": 0,
            "referenced_objects": 0,
            "unreferenced_objects": 0,
            "missing_objects": 0,
            "orphan_database_records": 0,
            "reclaimable_size": 0,
            "running_run_count": 0,
            "objects_by_kind": {},
            "objects_by_reference_type": {"referenced": 0, "unreferenced": 0, "missing": 0},
            "warnings": [],
        }

        if not self.db_path.exists():
            result["warnings"].append("No database found")
            return result

        with ProjectDatabase(self.db_path) as db:
            with get_session(db.session_factory) as session:
                proj_repo = ProjectRepository(session)
                project = proj_repo.get()
                if project:
                    result["project_name"] = project.name

                run_repo = RunRepository(session)
                result["total_runs"] = run_repo.count(project.id) if project else 0

                # Count running runs
                from researchtrace.domain.models import Run
                running_runs = session.query(Run).filter(Run.status == "running").all()
                result["running_run_count"] = len(running_runs)

                # Collect all referenced checksums from artifacts
                from researchtrace.domain.models import Artifact
                all_artifacts = session.query(Artifact).all()

                referenced_checksums: set[str] = set()
                artifact_checksums: set[str] = set()
                missing_count = 0
                objects_by_kind: dict[str, int] = {}

                for art in all_artifacts:
                    kind = art.artifact_kind or "other"
                    objects_by_kind[kind] = objects_by_kind.get(kind, 0) + 1

                    if art.checksum:
                        artifact_checksums.add(art.checksum)
                        if self.store.exists(art.checksum):
                            referenced_checksums.add(art.checksum)
                        else:
                            missing_count += 1

                # Also check run log artifacts
                from researchtrace.domain.models import Run as RunModel
                all_runs = session.query(RunModel).all()
                for run in all_runs:
                    for attr in ("stdout_artifact_id", "stderr_artifact_id"):
                        art_id = getattr(run, attr, None)
                        if art_id:
                            log_art = session.query(Artifact).filter(Artifact.id == art_id).first()
                            if log_art and log_art.checksum:
                                artifact_checksums.add(log_art.checksum)
                                if self.store.exists(log_art.checksum):
                                    referenced_checksums.add(log_art.checksum)

                # Walk object store to find all objects
                total_objects = 0
                total_size = 0
                store_checksums: set[str] = set()

                for p in self.store.root.rglob("*"):
                    if p.is_file() and not p.name.endswith(".tmp"):
                        total_objects += 1
                        total_size += p.stat().st_size
                        # Derive checksum from path: first2/rest
                        try:
                            rel = p.relative_to(self.store.root)
                            parts = rel.parts
                            if len(parts) == 2:
                                checksum = parts[0] + parts[1]
                                store_checksums.add(checksum)
                        except ValueError:
                            pass

                unreferenced_checksums = store_checksums - referenced_checksums
                reclaimable_size = sum(
                    self.store.retrieve(c).stat().st_size
                    for c in unreferenced_checksums
                    if self.store.exists(c)
                )

                # Count orphan database records
                orphan_count = self._count_orphan_records(session)

                result.update({
                    "object_count": total_objects,
                    "total_size": total_size,
                    "referenced_objects": len(referenced_checksums),
                    "unreferenced_objects": len(unreferenced_checksums),
                    "missing_objects": missing_count,
                    "orphan_database_records": orphan_count,
                    "reclaimable_size": reclaimable_size,
                    "objects_by_kind": objects_by_kind,
                    "objects_by_reference_type": {
                        "referenced": len(referenced_checksums),
                        "unreferenced": len(unreferenced_checksums),
                        "missing": missing_count,
                    },
                })

        return result

    # ── GC Plan ────────────────────────────────────────────────────────────

    def plan_gc(self) -> dict[str, Any]:
        """Plan garbage collection without modifying any files.

        Returns candidate objects, protected objects, and summary.
        """
        if not self.db_path.exists():
            return {
                "schema_version": SCHEMA_VERSION,
                "candidate_objects": [],
                "protected_objects": [],
                "missing_objects": [],
                "reclaimable_size": 0,
                "running_run_count": 0,
                "safe_to_execute": True,
                "reasons": ["No database found"],
            }

        with ProjectDatabase(self.db_path) as db:
            with get_session(db.session_factory) as session:
                # Collect referenced checksums
                referenced_checksums, missing_list = self._collect_referenced_checksums(session)

                # Check running runs
                from researchtrace.domain.models import Run
                running_runs = session.query(Run).filter(Run.status == "running").all()
                running_run_count = len(running_runs)

                # Also collect export-referenced checksums
                export_checksums, export_indeterminate = self._collect_export_checksums(session)
                all_protected = referenced_checksums | export_checksums

                # If any export is indeterminate, protect all objects (fail-closed)
                if export_indeterminate:
                    # Treat all objects as protected when export state is uncertain
                    all_objects_protected = True
                else:
                    all_objects_protected = False

        # Walk object store
        candidates = []
        protected = []
        reasons = []

        for p in self.store.root.rglob("*"):
            if not p.is_file() or p.name.endswith(".tmp"):
                continue

            try:
                rel = p.relative_to(self.store.root)
                parts = rel.parts
                if len(parts) != 2:
                    continue
                checksum = parts[0] + parts[1]
            except ValueError:
                continue

            size = p.stat().st_size
            obj_info = {
                "object_id": checksum[:12],
                "checksum": checksum,
                "path": str(rel),
                "size": size,
            }

            if all_objects_protected:
                # Fail-closed: all objects protected due to indeterminate export state
                obj_info["reason"] = "protected:indeterminate_export"
                protected.append(obj_info)
            elif checksum in all_protected:
                obj_info["reason"] = "referenced by database"
                protected.append(obj_info)
            else:
                obj_info["reason"] = "unreferenced"
                obj_info["safe_action"] = "delete"
                candidates.append(obj_info)

        reclaimable_size = sum(c["size"] for c in candidates)

        if running_run_count > 0:
            reasons.append(f"{running_run_count} running run(s) detected - logs and artifacts protected")

        return {
            "schema_version": SCHEMA_VERSION,
            "candidate_objects": candidates,
            "protected_objects": protected,
            "missing_objects": missing_list,
            "reclaimable_size": reclaimable_size,
            "running_run_count": running_run_count,
            "safe_to_execute": len(candidates) > 0,
            "reasons": reasons,
        }

    # ── GC Execute ─────────────────────────────────────────────────────────

    def execute_gc(self, confirm: bool = False, dry_run: bool = True, plan: Optional[dict] = None) -> dict[str, Any]:
        """Execute garbage collection.

        Args:
            confirm: Must be True to actually delete.
            dry_run: If True, only plan without deleting.
            plan: Optional pre-generated plan to execute. If None, generates fresh plan.
                  When a plan is provided, execute still re-checks each candidate.
        """
        if dry_run:
            return plan if plan else self.plan_gc()

        if not confirm:
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "error",
                "error": "confirmation_required",
                "message": "confirm=true required to execute GC",
            }

        # Use provided plan or generate fresh one
        if plan is None:
            plan = self.plan_gc()

        if not plan.get("safe_to_execute"):
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "skipped",
                "message": "No candidates to remove",
            }

        # Re-verify each candidate before deletion
        removed = []
        skipped = []

        for candidate in plan["candidate_objects"]:
            checksum = candidate["checksum"]

            # Re-verify: object still exists?
            if not self.store.exists(checksum):
                skipped.append({"checksum": checksum[:12], "reason": "already_missing"})
                continue

            # Re-verify: still unreferenced? (checks all sources including exports)
            still_referenced = self._is_checksum_referenced(checksum)
            if still_referenced:
                skipped.append({"checksum": checksum[:12], "reason": "newly_referenced"})
                continue

            # Safe to delete
            try:
                obj_path = self.store.retrieve(checksum)
                obj_path.unlink()
                removed.append(checksum[:12])
            except OSError as e:
                skipped.append({"checksum": checksum[:12], "reason": f"io_error: {e}"})

        return {
            "schema_version": SCHEMA_VERSION,
            "status": "completed",
            "removed_count": len(removed),
            "skipped_count": len(skipped),
            "removed": removed,
            "skipped": skipped,
            "bytes_freed": sum(c["size"] for c in plan["candidate_objects"] if c["checksum"][:12] in removed),
        }

    # ── Vacuum ─────────────────────────────────────────────────────────────

    def vacuum(self, confirm: bool = False) -> dict[str, Any]:
        """Vacuum the database to reclaim space.

        Args:
            confirm: Must be True to actually vacuum.
        """
        if not confirm:
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "error",
                "error": "confirmation_required",
                "message": "confirm=true required to vacuum",
            }

        if not self.db_path.exists():
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "no_database",
                "freed_bytes": 0,
            }

        # Check for running runs
        running_count = self._count_running_runs()
        if running_count > 0:
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "error",
                "error": "running_run_detected",
                "message": f"Cannot vacuum: {running_count} running run(s) detected",
                "running_run_count": running_count,
            }

        try:
            old_size = self.db_path.stat().st_size
            conn = sqlite3.connect(str(self.db_path))
            conn.execute("VACUUM")
            conn.close()
            new_size = self.db_path.stat().st_size
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "vacuumed",
                "freed_bytes": old_size - new_size,
                "new_size": new_size,
            }
        except Exception as e:
            return {
                "schema_version": SCHEMA_VERSION,
                "status": "error",
                "error": "vacuum_failed",
                "message": str(e)[:200],
            }

    # ── Orphan Detection ───────────────────────────────────────────────────

    def find_orphans(self) -> dict[str, Any]:
        """Find orphaned objects and database records.

        Returns detailed breakdown by category.
        """
        result: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "unreferenced_objects": [],
            "missing_objects": [],
            "orphan_artifact_records": [],
            "orphan_run_object_references": [],
            "orphan_export_references": [],
            "orphan_log_references": [],
            "stale_temporary_objects": [],
            "summary": {},
        }

        if not self.db_path.exists():
            result["summary"] = {"total_issues": 0}
            return result

        with ProjectDatabase(self.db_path) as db:
            with get_session(db.session_factory) as session:
                referenced_checksums, missing_list = self._collect_referenced_checksums(session)

                # Find unreferenced objects in store
                for p in self.store.root.rglob("*"):
                    if not p.is_file():
                        continue

                    if p.name.endswith(".tmp"):
                        result["stale_temporary_objects"].append({
                            "kind": "stale_temp",
                            "path": str(p.relative_to(self.store.root)),
                            "size": p.stat().st_size,
                            "safe_action": "delete",
                        })
                        continue

                    try:
                        rel = p.relative_to(self.store.root)
                        parts = rel.parts
                        if len(parts) != 2:
                            continue
                        checksum = parts[0] + parts[1]
                    except ValueError:
                        continue

                    if checksum not in referenced_checksums:
                        result["unreferenced_objects"].append({
                            "kind": "unreferenced_object",
                            "object_id": checksum[:12],
                            "checksum": checksum,
                            "size": p.stat().st_size,
                            "safe_action": "delete",
                        })

                # Missing objects already collected
                for item in missing_list:
                    result["missing_objects"].append({
                        "kind": "missing_object",
                        "object_id": item["checksum"][:12],
                        "checksum": item["checksum"],
                        "record_id": item.get("artifact_id"),
                        "reason": "Database references object that does not exist in store",
                        "safe_action": "none",
                    })

                # Orphan artifact records (artifacts with no valid run)
                from researchtrace.domain.models import Artifact, RunArtifact, Run
                all_artifacts = session.query(Artifact).all()
                all_run_ids = {r.id for r in session.query(Run.id).all()}

                orphan_arts = []
                for art in all_artifacts:
                    # Check if artifact is linked to any run
                    links = session.query(RunArtifact).filter(RunArtifact.artifact_id == art.id).count()
                    if links == 0:
                        orphan_arts.append(art)

                for art in orphan_arts:
                    result["orphan_artifact_records"].append({
                        "kind": "orphan_artifact",
                        "record_id": art.id,
                        "path": art.original_relative_path,
                        "reason": "Artifact not linked to any run",
                        "safe_action": "report_only",
                    })

                # Orphan run log references
                all_runs = session.query(Run).all()
                for run in all_runs:
                    for attr in ("stdout_artifact_id", "stderr_artifact_id"):
                        art_id = getattr(run, attr, None)
                        if art_id:
                            log_art = session.query(Artifact).filter(Artifact.id == art_id).first()
                            if not log_art:
                                result["orphan_log_references"].append({
                                    "kind": "orphan_log_reference",
                                    "record_id": run.id,
                                    "artifact_id": art_id,
                                    "reason": f"Run.{attr} references non-existent artifact",
                                    "safe_action": "report_only",
                                })

        result["summary"] = {
            "total_issues": (
                len(result["unreferenced_objects"])
                + len(result["missing_objects"])
                + len(result["orphan_artifact_records"])
                + len(result["orphan_run_object_references"])
                + len(result["orphan_export_references"])
                + len(result["orphan_log_references"])
                + len(result["stale_temporary_objects"])
            ),
        }

        return result

    # ── Internal helpers ───────────────────────────────────────────────────

    def _collect_referenced_checksums(self, session) -> tuple[set[str], list[dict]]:
        """Collect all checksums referenced by database records."""
        from researchtrace.domain.models import Artifact, Run

        referenced: set[str] = set()
        missing: list[dict] = []

        # Artifact checksums
        for art in session.query(Artifact).all():
            if art.checksum:
                if self.store.exists(art.checksum):
                    referenced.add(art.checksum)
                else:
                    missing.append({"checksum": art.checksum, "artifact_id": art.id})

        # Run log artifacts
        for run in session.query(Run).all():
            for attr in ("stdout_artifact_id", "stderr_artifact_id"):
                art_id = getattr(run, attr, None)
                if art_id:
                    log_art = session.query(Artifact).filter(Artifact.id == art_id).first()
                    if log_art and log_art.checksum:
                        if self.store.exists(log_art.checksum):
                            referenced.add(log_art.checksum)
                        else:
                            missing.append({"checksum": log_art.checksum, "artifact_id": log_art.id})

        return referenced, missing

    def _collect_export_checksums(self, session) -> tuple[set[str], bool]:
        """Collect checksums from formal ResearchTrace export bundles only.

        Scans only the formal .researchtrace/exports/ directory.
        Does NOT scan user data ZIPs in project root.

        Returns:
            (checksums, indeterminate):
            - checksums: set of valid checksums found
            - indeterminate: True if any bundle was unreadable/invalid (fail-closed)
        """
        from researchtrace.services.export_service import collect_export_checksums_from_bundle

        checksums: set[str] = set()
        indeterminate = False

        # Only scan formal export directory
        export_dir = self.project_root / ".researchtrace" / "exports"
        if not export_dir.exists():
            return checksums, indeterminate

        for bundle in export_dir.glob("*.zip"):
            if bundle.is_file():
                result = collect_export_checksums_from_bundle(bundle)
                if result.status == "valid":
                    checksums.update(result.checksums)
                elif result.status in ("invalid", "unreadable"):
                    # Fail-closed: cannot determine references from this bundle
                    indeterminate = True

        return checksums, indeterminate

    def _is_checksum_referenced(self, checksum: str) -> bool:
        """Check if a checksum is currently referenced by any database record or export bundle.

        Checks:
        1. Artifact table checksum
        2. Run stdout/stderr artifacts
        3. RunLog finalized objects
        4. Running/writing/finalizing/failed/recovered RunLogs (fail-closed)
        5. Export bundles in formal directory (fail-closed if any bundle is unreadable)
        """
        if not self.db_path.exists():
            return False

        with ProjectDatabase(self.db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Artifact, Run, RunLog

                # Check artifacts
                art = session.query(Artifact).filter(Artifact.checksum == checksum).first()
                if art:
                    return True

                # Check run stdout/stderr artifacts
                for run in session.query(Run).all():
                    for attr in ("stdout_artifact_id", "stderr_artifact_id"):
                        art_id = getattr(run, attr, None)
                        if art_id:
                            log_art = session.query(Artifact).filter(Artifact.id == art_id).first()
                            if log_art and log_art.checksum == checksum:
                                return True

                # Check RunLog finalized objects
                runlog = session.query(RunLog).filter(
                    RunLog.object_checksum == checksum,
                    RunLog.state == "finalized"
                ).first()
                if runlog:
                    return True

                # Fail-closed: protect objects when RunLogs are in active states
                active_states = ["writing", "finalizing", "failed", "recovered"]
                active_runlog = session.query(RunLog).filter(
                    RunLog.state.in_(active_states)
                ).first()
                if active_runlog:
                    return True

                # Check running runs (fail-closed: protect all objects when runs are active)
                running_count = session.query(Run).filter(Run.status == "running").count()
                if running_count > 0:
                    return True

        # Check export bundles (formal directory only)
        export_checksums, indeterminate = self._collect_export_checksums(None)

        # If any bundle was unreadable/invalid, fail-closed: protect all objects
        if indeterminate:
            return True

        if checksum in export_checksums:
            return True

        return False

    def _count_running_runs(self) -> int:
        """Count currently running runs."""
        if not self.db_path.exists():
            return 0
        with ProjectDatabase(self.db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Run
                return session.query(Run).filter(Run.status == "running").count()

    def _count_orphan_records(self, session) -> int:
        """Count orphaned database records."""
        from researchtrace.domain.models import Artifact, RunArtifact
        count = 0
        for art in session.query(Artifact).all():
            links = session.query(RunArtifact).filter(RunArtifact.artifact_id == art.id).count()
            if links == 0:
                count += 1
        return count
