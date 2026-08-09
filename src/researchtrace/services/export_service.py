"""Export service for creating run bundles with complete data."""
from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from researchtrace.services.metric_selection import select_final_point
from researchtrace.services.run_resolver import resolve_run_id
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import (
    ArtifactRepository,
    FileChangeRepository,
    MetricPointRepository,
    MetricSeriesRepository,
    NoteRepository,
)

MANIFEST_SCHEMA_VERSION = 3


def export_run(
    project_root: Path,
    db_path: Path,
    run_id_prefix: str,
    output_path: Path,
    allow_sensitive: bool = False,
) -> Path:
    """Export a run as a self-contained zip bundle with complete data."""
    export_id = str(uuid4())

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = resolve_run_id(session, run_id_prefix)
            art_repo = ArtifactRepository(session)
            artifacts = art_repo.get_for_run(run.id)

            # Privacy Gate check
            blocked_artifacts = []
            for ra, art in artifacts:
                export_decision = art.export_decision or art.policy_decision
                if export_decision == "block":
                    blocked_artifacts.append({"path": art.original_relative_path, "reason": art.decision_reason})
                elif art.scan_status != "scanned" and not allow_sensitive:
                    blocked_artifacts.append({"path": art.original_relative_path, "reason": "Not scanned"})

            if blocked_artifacts and not allow_sensitive:
                raise ValueError(
                    f"Export blocked: {len(blocked_artifacts)} artifact(s) contain sensitive content. "
                    f"Use --allow-sensitive to override.\n"
                    + "\n".join(f"  - {a['path']}: {a['reason']}" for a in blocked_artifacts[:5])
                )

            # Collect project info
            from researchtrace.storage.repositories import ProjectRepository
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()

            # Collect all data
            fc_repo = FileChangeRepository(session)
            file_changes = fc_repo.get_for_run(run.id)
            note_repo = NoteRepository(session)
            notes = note_repo.get_for_run(run.id)
            series_repo = MetricSeriesRepository(session)
            point_repo = MetricPointRepository(session)
            series_list = series_repo.get_for_run(run.id)

            # Collect stdout/stderr content
            stdout_content, stdout_meta = _collect_log_content(project_root, art_repo, run.stdout_artifact_id)
            stderr_content, stderr_meta = _collect_log_content(project_root, art_repo, run.stderr_artifact_id)

            # Collect git diff
            git_diff_content = ""
            if run.git_snapshot and run.git_snapshot.tracked_diff_artifact_id:
                art = art_repo.get(run.git_snapshot.tracked_diff_artifact_id)
                if art and art.object_store_path:
                    path = project_root / ".researchtrace" / "objects" / art.object_store_path
                    if path.exists():
                        git_diff_content = path.read_text(encoding="utf-8", errors="replace")

            # Build metric series with actual data
            metric_series = []
            metric_points = []
            final_selections = []
            conflicts = []
            metric_evidence = []

            for s in series_list:
                points = point_repo.get_for_series(s.id)
                series_data = {
                    "series_id": s.id,
                    "name": s.name,
                    "unit": s.unit,
                    "direction": s.direction,
                    "value_type": s.value_type,
                    "run_id": s.run_id,
                    "point_count": len(points),
                }
                metric_series.append(series_data)

                # Export actual points
                for p in points:
                    point_data = {
                        "point_id": p.id,
                        "series_id": p.series_id,
                        "step": p.step,
                        "epoch": p.epoch,
                        "sequence": p.sequence,
                        "numeric_value": p.numeric_value,
                        "text_value": p.text_value,
                        "conflict_status": p.conflict_status,
                        "recorded_at": p.recorded_at.isoformat() if p.recorded_at else None,
                    }
                    metric_points.append(point_data)

                    # Export evidence
                    for ev in p.evidence:
                        metric_evidence.append({
                            "evidence_id": ev.id,
                            "point_id": p.id,
                            "source_type": ev.source_type,
                            "confidence": ev.confidence,
                        })

                    # Collect conflicts
                    if p.conflict_status == "conflicting":
                        conflicts.append({
                            "point_id": p.id,
                            "series_name": s.name,
                            "step": p.step,
                            "epoch": p.epoch,
                            "numeric_value": p.numeric_value,
                        })

                # Compute FinalSelection using unified service
                point_dicts = [
                    {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                     "numeric_value": p.numeric_value, "text_value": p.text_value,
                     "conflict_status": p.conflict_status,
                     "recorded_at": str(p.recorded_at) if p.recorded_at else None}
                    for p in points
                ]
                sel = select_final_point(point_dicts, name=s.name)
                final_selections.append({
                    "series_name": s.name,
                    "unit": s.unit,
                    "direction": s.direction,
                    "final_status": "conflicting" if sel.has_conflicts else "resolved",
                    "final_value": sel.final_value,
                    "final_text": sel.final_text,
                    "final_step": sel.final_step,
                    "final_epoch": sel.final_epoch,
                    "point_count": sel.point_count,
                    "selection_reason": sel.selection_reason,
                    "has_conflicts": sel.has_conflicts,
                })

            # Collect research entities
            research = _collect_research_data(session)

            # Collect privacy decisions
            privacy_decisions = []
            for ra, art in artifacts:
                privacy_decisions.append({
                    "artifact_id": art.id,
                    "path": art.original_relative_path,
                    "artifact_class": art.classification,
                    "format_status": art.format_status,
                    "detected_format": art.detected_format,
                    "content_risk": art.content_risk,
                    "scan_status": art.scan_status,
                    "storage_decision": art.storage_decision,
                    "export_decision": art.export_decision or art.policy_decision,
                    "decision_reason": art.decision_reason,
                    "scanner_version": art.scanner_version,
                    "scanned_at": art.scanned_at.isoformat() if art.scanned_at else None,
                })

            # Collect storage summary
            from researchtrace.services.storage_service import StorageService
            storage_svc = StorageService(project_root)
            storage_summary = storage_svc.stats()

            # Build manifest
            manifest: dict[str, Any] = {
                "schema_version": MANIFEST_SCHEMA_VERSION,
                "export_id": export_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "export_format": "researchtrace-run-bundle",
                "project": {
                    "project_id": project.id if project else None,
                    "name": project.name if project else None,
                    "schema_revision": "004",
                },
                "runs": [{
                    "run_id": run.id,
                    "name": run.name,
                    "command": run.display_command,
                    "status": run.status,
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                    "duration_ms": run.duration_ms,
                    "exit_code": run.exit_code,
                    "git": _serialize_git(run.git_snapshot),
                    "environment": _serialize_env(run.environment_snapshot),
                }],
                "metrics": {
                    "series": metric_series,
                    "points": metric_points,
                    "final_selections": final_selections,
                    "evidence": metric_evidence,
                    "conflicts": conflicts,
                },
                "research": research,
                "privacy": privacy_decisions,
                "storage": {
                    "object_count": storage_summary.get("object_count", 0),
                    "total_size": storage_summary.get("total_size", 0),
                    "referenced_objects": storage_summary.get("referenced_objects", 0),
                    "unreferenced_objects": storage_summary.get("unreferenced_objects", 0),
                    "missing_objects": storage_summary.get("missing_objects", 0),
                    "running_run_count": storage_summary.get("running_run_count", 0),
                },
                "logs": {
                    "stdout": stdout_meta,
                    "stderr": stderr_meta,
                },
                "objects": [],
                "artifacts": [],
                "notes": [{"kind": n.kind, "body": n.body, "created_at": n.created_at.isoformat() if n.created_at else None} for n in notes],
                "tags": [t.name for t in run.tags],
                "file_changes": [{"path": fc.relative_path, "change_type": fc.change_type} for fc in file_changes],
                "blocked_items": [],
                "metadata_only_items": [],
                "warnings": [],
            }

            # Add git/environment
            if run.git_snapshot:
                manifest["git"] = manifest["runs"][0]["git"]
            if run.environment_snapshot:
                manifest["environment"] = manifest["runs"][0]["environment"]

            # Build artifacts list with privacy and checksums
            exported_checksums: set[str] = set()
            for ra, art in artifacts:
                export_decision = art.export_decision or art.policy_decision
                included_as = "content"
                if export_decision == "block":
                    included_as = "blocked"
                    manifest["blocked_items"].append(art.original_relative_path)
                elif export_decision == "metadata_only":
                    included_as = "metadata_only"
                    manifest["metadata_only_items"].append(art.original_relative_path)
                elif art.scan_status != "scanned":
                    included_as = "blocked" if not allow_sensitive else "content"

                obj_checksum = art.checksum
                if obj_checksum:
                    exported_checksums.add(obj_checksum)

                art_entry = {
                    "artifact_id": art.id,
                    "path": art.original_relative_path,
                    "kind": art.artifact_kind,
                    "size_bytes": art.size_bytes,
                    "checksum": obj_checksum,
                    "included_as": included_as,
                    "privacy_decision": export_decision,
                }
                manifest["artifacts"].append(art_entry)

                # Add to objects list
                manifest["objects"].append({
                    "object_id": obj_checksum[:12] if obj_checksum else None,
                    "logical_path": f"artifacts/{art.id}",
                    "size": art.size_bytes,
                    "checksum": obj_checksum,
                    "kind": art.artifact_kind,
                    "artifact_id": art.id,
                    "run_id": run.id,
                    "included_as": included_as,
                    "privacy_decision": export_decision,
                })

            # Create ZIP
            output_path.parent.mkdir(parents=True, exist_ok=True)
            checksums: dict[str, str] = {}

            with zipfile.ZipFile(str(output_path), "w", zipfile.ZIP_DEFLATED) as zf:
                manifest_json = json.dumps(manifest, indent=2)
                zf.writestr("export-manifest.json", manifest_json)
                checksums["export-manifest.json"] = hashlib.sha256(manifest_json.encode()).hexdigest()

                # Write logs
                from researchtrace.security.redactor import LogRedactor
                redactor = LogRedactor()

                if stdout_content:
                    redacted = redactor.redact(stdout_content)
                    zf.writestr("logs/stdout.txt", redacted)
                    checksums["logs/stdout.txt"] = hashlib.sha256(redacted.encode()).hexdigest()
                if stderr_content:
                    redacted = redactor.redact(stderr_content)
                    zf.writestr("logs/stderr.txt", redacted)
                    checksums["logs/stderr.txt"] = hashlib.sha256(redacted.encode()).hexdigest()

                # Write git diff
                if git_diff_content:
                    redacted = redactor.redact(git_diff_content)
                    zf.writestr("git/diff.patch", redacted)
                    checksums["git/diff.patch"] = hashlib.sha256(redacted.encode()).hexdigest()

                # Copy artifact files
                for ra, art in artifacts:
                    export_decision = art.export_decision or art.policy_decision
                    if export_decision == "block" or (export_decision == "metadata_only"):
                        continue  # Don't include blocked/metadata-only content

                    if art.object_store_path and art.storage_mode == "copied":
                        store_path = project_root / ".researchtrace" / "objects" / art.object_store_path
                        if store_path.exists():
                            arc_name = f"artifacts/{art.id}"
                            zf.write(str(store_path), arc_name)
                            with open(store_path, "rb") as f:
                                checksums[arc_name] = hashlib.sha256(f.read()).hexdigest()

                zf.writestr("checksums.json", json.dumps(checksums, indent=2))

    return output_path


def _collect_log_content(project_root: Path, art_repo: ArtifactRepository, artifact_id: Optional[str]) -> tuple[str, dict]:
    """Collect log content and metadata."""
    if not artifact_id:
        return "", {"artifact_id": None, "checksum": None, "size": 0, "line_count": 0}

    art = art_repo.get(artifact_id)
    if not art or not art.object_store_path:
        return "", {"artifact_id": artifact_id, "checksum": None, "size": 0, "line_count": 0}

    path = project_root / ".researchtrace" / "objects" / art.object_store_path
    if not path.exists():
        return "", {"artifact_id": artifact_id, "checksum": art.checksum, "size": 0, "line_count": 0}

    content = path.read_text(encoding="utf-8", errors="replace")
    return content, {
        "artifact_id": artifact_id,
        "checksum": art.checksum,
        "size": art.size_bytes,
        "line_count": content.count("\n") + 1 if content else 0,
    }


def _serialize_git(gs) -> Optional[dict]:
    """Serialize git snapshot."""
    if not gs:
        return None
    return {
        "branch": gs.branch,
        "commit_sha": gs.commit_sha,
        "commit_subject": gs.commit_subject,
        "repository_dirty": gs.repository_dirty,
    }


def _serialize_env(es) -> Optional[dict]:
    """Serialize environment snapshot."""
    if not es:
        return None
    return {
        "python_version": es.python_version,
        "platform": es.platform,
        "architecture": es.architecture,
    }


def _collect_research_data(session) -> dict:
    """Collect research entities with actual data."""
    from researchtrace.domain.research import ExperimentGroup, ResearchDecision, FailureMemory

    groups = []
    for g in session.query(ExperimentGroup).all():
        groups.append({
            "group_id": g.id,
            "name": g.name,
            "group_type": g.group_type,
            "description": g.description,
            "members": [{"run_id": m.run_id} for m in g.members] if g.members else [],
        })

    decisions = []
    for d in session.query(ResearchDecision).all():
        decisions.append({
            "decision_id": d.id,
            "question": d.question,
            "decision": d.decision,
            "status": d.status,
            "evidence_links": [{"run_id": e.run_id} for e in d.evidence_links] if hasattr(d, "evidence_links") and d.evidence_links else [],
        })

    failures = []
    for f in session.query(FailureMemory).all():
        failures.append({
            "failure_id": f.id,
            "run_id": f.run_id,
            "failure_category": f.failure_category,
            "root_cause": f.root_cause,
            "title": f.title,
            "symptom": f.symptom,
            "attempt": f.attempt,
            "result": f.result,
            "retry_condition": f.retry_condition,
            "status": f.status,
        })

    return {
        "experiment_groups": groups,
        "research_decisions": decisions,
        "failure_memory": failures,
    }


def verify_export_bundle(bundle_path: Path) -> dict:
    """Verify an export bundle for integrity and privacy compliance."""
    result = {
        "valid": True,
        "errors": [],
        "warnings": [],
        "checked_objects": 0,
        "missing_objects": 0,
        "checksum_mismatches": 0,
        "privacy_violations": 0,
    }

    if not bundle_path.exists():
        result["valid"] = False
        result["errors"].append("Bundle file does not exist")
        return result

    if not zipfile.is_zipfile(str(bundle_path)):
        result["valid"] = False
        result["errors"].append("Not a valid ZIP file")
        return result

    with zipfile.ZipFile(str(bundle_path), "r") as zf:
        names = zf.namelist()

        if "export-manifest.json" not in names:
            result["valid"] = False
            result["errors"].append("Missing export-manifest.json")
            return result

        try:
            manifest = json.loads(zf.read("export-manifest.json"))
        except json.JSONDecodeError as e:
            result["valid"] = False
            result["errors"].append(f"Invalid manifest JSON: {e}")
            return result

        schema_version = manifest.get("schema_version")
        if schema_version not in (2, 3):
            result["warnings"].append(f"Unsupported schema version: {schema_version}")

        # Check required top-level fields for v3
        if schema_version == 3:
            required_fields = ["schema_version", "export_id", "created_at", "runs", "metrics", "research", "privacy", "storage", "objects", "artifacts"]
            for field in required_fields:
                if field not in manifest:
                    result["warnings"].append(f"Missing top-level field: {field}")

        # Check checksums file
        checksums = {}
        if "checksums.json" in names:
            try:
                checksums = json.loads(zf.read("checksums.json"))
            except json.JSONDecodeError as e:
                result["warnings"].append(f"Invalid checksums.json: {e}")

        # Check manifest checksum
        manifest_json_bytes = zf.read("export-manifest.json")
        computed_manifest_checksum = hashlib.sha256(manifest_json_bytes).hexdigest()
        if "export-manifest.json" in checksums:
            if checksums["export-manifest.json"] != computed_manifest_checksum:
                result["valid"] = False
                result["errors"].append("Manifest checksum mismatch")
                result["checksum_mismatches"] += 1

        # Check objects
        seen_paths = set()
        for artifact in manifest.get("artifacts", []):
            art_path = artifact.get("path", "")
            included_as = artifact.get("included_as", "content")

            # Check for path traversal
            if ".." in art_path:
                result["valid"] = False
                result["errors"].append(f"Path traversal detected: {art_path}")
                result["privacy_violations"] += 1

            # Check for absolute paths
            if art_path.startswith("/") or (len(art_path) > 1 and art_path[1] == ":"):
                result["valid"] = False
                result["errors"].append(f"Absolute path detected: {art_path}")

            # Check for duplicate paths
            if art_path in seen_paths:
                result["valid"] = False
                result["errors"].append(f"Duplicate path: {art_path}")
            seen_paths.add(art_path)

            # Check included objects
            if artifact.get("artifact_id"):
                arc_path = f"artifacts/{artifact['artifact_id']}"
                if included_as == "content" and arc_path in names:
                    result["checked_objects"] += 1
                    if arc_path in checksums:
                        data = zf.read(arc_path)
                        computed = hashlib.sha256(data).hexdigest()
                        if computed != checksums[arc_path]:
                            result["valid"] = False
                            result["errors"].append(f"Checksum mismatch: {arc_path}")
                            result["checksum_mismatches"] += 1

            # Privacy compliance
            if included_as == "blocked" and f"artifacts/{artifact.get('artifact_id')}" in names:
                result["valid"] = False
                result["errors"].append(f"Blocked artifact included: {art_path}")
                result["privacy_violations"] += 1

    return result


@dataclass
class ExportBundleParseResult:
    """Result of parsing an export bundle for GC reference checks."""
    status: str  # "valid", "invalid", "unreadable"
    checksums: set[str]
    warnings: list[str]


def collect_export_checksums_from_bundle(bundle_path: Path) -> ExportBundleParseResult:
    """Read checksums from an existing export bundle for GC protection.

    Returns:
        ExportBundleParseResult with status field:
        - "valid": bundle successfully parsed, checksums field is accurate
        - "invalid": bundle structure is wrong or manifest is malformed
        - "unreadable": bundle cannot be opened or read at all

    Caller must check status before interpreting checksums:
    - "valid" with empty checksums: bundle has no object references
    - "invalid" or "unreadable": cannot determine references, must fail-closed
    """
    if not bundle_path.exists():
        return ExportBundleParseResult(
            status="unreadable",
            checksums=set(),
            warnings=["Bundle file does not exist"]
        )

    try:
        if not zipfile.is_zipfile(str(bundle_path)):
            return ExportBundleParseResult(
                status="unreadable",
                checksums=set(),
                warnings=["File is not a valid ZIP"]
            )
    except Exception as e:
        return ExportBundleParseResult(
            status="unreadable",
            checksums=set(),
            warnings=[f"Cannot check ZIP validity: {type(e).__name__}"]
        )

    try:
        with zipfile.ZipFile(str(bundle_path), "r") as zf:
            if "export-manifest.json" not in zf.namelist():
                return ExportBundleParseResult(
                    status="invalid",
                    checksums=set(),
                    warnings=["export-manifest.json not found in bundle"]
                )

            try:
                manifest_data = zf.read("export-manifest.json")
                manifest = json.loads(manifest_data)
            except json.JSONDecodeError as e:
                return ExportBundleParseResult(
                    status="invalid",
                    checksums=set(),
                    warnings=[f"Manifest JSON is invalid: {e.msg}"]
                )
            except Exception as e:
                return ExportBundleParseResult(
                    status="unreadable",
                    checksums=set(),
                    warnings=[f"Cannot read manifest: {type(e).__name__}"]
                )

            if not isinstance(manifest, dict):
                return ExportBundleParseResult(
                    status="invalid",
                    checksums=set(),
                    warnings=["Manifest is not a JSON object"]
                )

            # Validate schema version
            schema_version = manifest.get("schema_version")
            if schema_version is None:
                return ExportBundleParseResult(
                    status="invalid",
                    checksums=set(),
                    warnings=["Manifest missing schema_version"]
                )

            # Only process artifacts with valid checksums
            checksums: list[str] = []
            warnings: list[str] = []
            has_invalid_checksums = False
            for art in manifest.get("artifacts", []):
                if not isinstance(art, dict):
                    warnings.append("Non-dict entry in artifacts list")
                    has_invalid_checksums = True
                    continue
                checksum = art.get("checksum")
                if checksum is None:
                    continue
                if not isinstance(checksum, str):
                    warnings.append(f"Invalid checksum type: {type(checksum).__name__}")
                    has_invalid_checksums = True
                    continue
                if len(checksum) != 64:
                    warnings.append(f"Invalid checksum length: {len(checksum)}")
                    has_invalid_checksums = True
                    continue
                checksums.append(checksum)

            # If there were any invalid checksums, treat as invalid (fail-closed)
            if has_invalid_checksums:
                return ExportBundleParseResult(
                    status="invalid",
                    checksums=set(),
                    warnings=warnings
                )

            return ExportBundleParseResult(
                status="valid",
                checksums=set(checksums),
                warnings=warnings
            )

    except Exception as e:
        return ExportBundleParseResult(
            status="unreadable",
            checksums=set(),
            warnings=[f"Unexpected error: {type(e).__name__}"]
        )
