"""Privacy API endpoints."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, Query
from sqlalchemy.orm import Session

from researchtrace.domain.models import Artifact, RunArtifact
from researchtrace.storage.repositories import (
    ArtifactRepository,
    ProjectRepository,
    RunRepository,
)
from researchtrace.storage.database import get_session

FORMAT_DETECTOR_VERSION = "1.0.0"


def register_privacy_routes(app, get_db, get_project_root):
    """Register privacy API routes on the given FastAPI app."""

    @app.get("/api/v1/privacy/summary")
    def privacy_summary():
        """Get privacy summary across recent runs."""
        db = get_db()
        with get_session(db.session_factory) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                raise HTTPException(404, "No project")

            run_repo = RunRepository(session)
            runs = run_repo.list_runs(project.id, limit=10)
            if not runs:
                return {
                    "schema_version": 1,
                    "total_artifacts": 0,
                    "by_decision": {},
                    "by_risk": {},
                    "by_run": [],
                }

            art_repo = ArtifactRepository(session)
            all_artifacts = []
            run_summaries = []

            for r in runs:
                artifacts = art_repo.get_for_run(r.id)
                run_art_count = len(artifacts)
                run_secrets = sum(1 for _, a in artifacts if a.content_risk == "secrets_found")
                run_blocked = sum(1 for _, a in artifacts if a.policy_decision == "block")
                run_summaries.append({
                    "run_id": r.id[:8],
                    "total": run_art_count,
                    "secrets_found": run_secrets,
                    "blocked": run_blocked,
                })
                all_artifacts.extend(artifacts)

            total = len(all_artifacts)
            by_decision = {}
            by_risk = {}
            for _, a in all_artifacts:
                dec = a.policy_decision or "unknown"
                by_decision[dec] = by_decision.get(dec, 0) + 1
                risk = a.content_risk or "unknown"
                by_risk[risk] = by_risk.get(risk, 0) + 1

            return {
                "schema_version": 1,
                "total_artifacts": total,
                "by_decision": by_decision,
                "by_risk": by_risk,
                "by_run": run_summaries,
            }

    @app.get("/api/v1/artifacts/{artifact_id}/privacy")
    def artifact_privacy(artifact_id: str):
        """Get privacy details for a specific artifact."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError

        db = get_db()
        with get_session(db.session_factory) as session:
            try:
                art = resolve_artifact_id(session, artifact_id)
            except InvalidArtifactIdError:
                raise HTTPException(422, detail={"error": {"code": "invalid_artifact_id", "message": "Invalid artifact ID format"}})
            except ArtifactNotFoundError:
                raise HTTPException(404, detail={"error": {"code": "artifact_not_found", "message": f"Artifact not found: {artifact_id[:12]}"}})
            except AmbiguousArtifactIdError:
                raise HTTPException(409, detail={"error": {"code": "ambiguous_artifact_id", "message": f"Ambiguous artifact prefix: multiple matches"}})

            return {
                "schema_version": 1,
                "data": {
                    "id": art.id,
                    "path": art.original_relative_path,
                    "artifact_class": art.classification,
                    "format_status": art.format_status,
                    "detected_format": art.detected_format,
                    "content_risk": art.content_risk,
                    "scan_status": art.scan_status,
                    "storage_decision": art.storage_decision,
                    "export_decision": art.export_decision,
                    "decision_reason": art.decision_reason,
                    "scanner_version": art.scanner_version,
                    "format_detector_version": art.format_detector_version,
                    "scanned_at": art.scanned_at.isoformat() if art.scanned_at else None,
                    "evidence_source": "file" if art.object_store_path else "metadata_only",
                },
            }

    @app.post("/api/v1/privacy/scan")
    def privacy_scan(body: dict):
        """Scan artifacts for secrets and update privacy decisions."""
        run_id = body.get("run_id")
        artifact_id = body.get("artifact_id")
        force = body.get("force", False)

        if not run_id and not artifact_id:
            raise HTTPException(400, detail={"error": {"code": "missing_parameter", "message": "run_id or artifact_id required"}})

        db = get_db()
        root = get_project_root()

        with get_session(db.session_factory) as session:
            from researchtrace.security.artifact_policy import ArtifactPolicy, ScanStatus
            from researchtrace.security.format_detector import ArtifactFormatDetector, FormatStatus
            from researchtrace.services.run_resolver import resolve_run_id as resolve_run

            from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError

            policy = ArtifactPolicy()
            format_detector = ArtifactFormatDetector()
            art_repo = ArtifactRepository(session)

            artifacts_to_scan = []
            if artifact_id:
                try:
                    art = resolve_artifact_id(session, artifact_id)
                    artifacts_to_scan = [art]
                except InvalidArtifactIdError:
                    raise HTTPException(422, detail={"error": {"code": "invalid_artifact_id", "message": "Invalid artifact ID format"}})
                except ArtifactNotFoundError:
                    raise HTTPException(404, detail={"error": {"code": "artifact_not_found", "message": f"Artifact {artifact_id[:12]} not found"}})
                except AmbiguousArtifactIdError:
                    raise HTTPException(409, detail={"error": {"code": "ambiguous_artifact_id", "message": f"Ambiguous artifact prefix: multiple matches"}})
            else:
                run = resolve_run(session, run_id)
                run_artifacts = art_repo.get_for_run(run.id)
                artifacts_to_scan = [a for _, a in run_artifacts]

            results = []
            current_scanner_version = "1.0.0"

            for art in artifacts_to_scan:
                # Skip internal artifacts
                if art.original_relative_path.startswith("<"):
                    continue

                # Check if we should skip (already scanned and not forced)
                if not force and art.scanner_version == current_scanner_version and art.scanned_at:
                    results.append({
                        "artifact_id": art.id,
                        "path": art.original_relative_path,
                        "skipped": True,
                        "reason": "Already scanned with current version",
                    })
                    continue

                # Determine file path to scan - priority: object store > file path
                file_path = None
                evidence_source = "metadata_only"

                if art.object_store_path:
                    # Try object store first (immutable evidence)
                    store_path = root / ".researchtrace" / "objects" / art.object_store_path
                    if store_path.exists():
                        file_path = store_path
                        evidence_source = "object_store"

                # Fallback to file path if object store not available
                if file_path is None:
                    file_path = root / art.original_relative_path
                    if file_path.exists():
                        evidence_source = "file"
                    else:
                        # Cannot scan - mark as not scanned
                        art.scan_status = "not_scanned"
                        art.content_risk = "unknown"
                        art.storage_decision = "metadata_only"
                        art.export_decision = "metadata_only"
                        art.decision_reason = f"No evidence available for scanning - {evidence_source}"
                        results.append({
                            "artifact_id": art.id,
                            "path": art.original_relative_path,
                            "scan_status": "not_scanned",
                            "content_risk": "unknown",
                            "storage_decision": "metadata_only",
                            "export_decision": "metadata_only",
                            "evidence_source": evidence_source,
                        })
                        continue

                # Perform format detection
                ext = Path(art.original_relative_path).suffix.lower()
                format_result = format_detector.detect(file_path, ext)

                # Perform privacy scan
                decision = policy.decide(art.original_relative_path, art.size_bytes, file_path)

                # Update artifact with all results
                art.format_status = format_result.status.value
                art.detected_format = format_result.detected_format
                art.format_detector_version = FORMAT_DETECTOR_VERSION

                art.classification = decision.sensitivity.value
                art.content_risk = decision.scan_status.value
                art.scan_status = "scanned"
                art.policy_decision = decision.decision.value
                art.storage_decision = decision.decision.value
                art.export_decision = decision.decision.value
                art.decision_reason = decision.reason
                art.scanner_version = current_scanner_version
                art.scanned_at = datetime.now(timezone.utc)
                art.scanned_bytes = art.size_bytes

                results.append({
                    "artifact_id": art.id,
                    "path": art.original_relative_path,
                    "format_status": art.format_status,
                    "detected_format": art.detected_format,
                    "classification": art.classification,
                    "content_risk": art.content_risk,
                    "scan_status": art.scan_status,
                    "storage_decision": art.storage_decision,
                    "export_decision": art.export_decision,
                    "decision_reason": art.decision_reason,
                    "scanner_version": art.scanner_version,
                    "format_detector_version": art.format_detector_version,
                    "evidence_source": evidence_source,
                })

            session.flush()
            return {
                "schema_version": 1,
                "total": len(results),
                "scanner_version": current_scanner_version,
                "force_used": force,
                "results": results,
            }
