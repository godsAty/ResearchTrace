"""FastAPI application for ResearchTrace."""

from __future__ import annotations

import logging
import urllib.parse
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import FileResponse, JSONResponse

from researchtrace import __version__
from researchtrace.api.schemas import (
    ArtifactResponse,
    CompareResponse,
    ErrorResponse,
    FileChangeResponse,
    HealthResponse,
    MetricResponse,
    NoteCreateRequest,
    NoteResponse,
    NoteUpdateRequest,
    ProjectResponse,
    ReportResponse,
    RunDetailResponse,
    RunListResponse,
    RunSummary,
    SettingsResponse,
    TagRequest,
)
from researchtrace.config.settings import load_config
from researchtrace.exceptions import (
    AmbiguousRunIdError,
    InvalidRunIdError,
    RunNotFoundError,
)
from researchtrace.services.entity_resolver import EntityResolver
from researchtrace.services.research_dto import (
    GroupCreate,
    GroupUpdate,
    GroupResponse,
    GroupListResponse,
    GroupMemberResponse,
    DecisionCreate,
    DecisionUpdate,
    DecisionResponse,
    DecisionListResponse,
    DecisionEvidenceResponse,
    FailureCreate,
    FailureUpdate,
    FailureResponse,
    FailureListResponse,
    PaginationMeta,
    SCHEMA_VERSION,
)
from researchtrace.services.run_resolver import resolve_run_id
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import (
    ArtifactRepository,
    FileChangeRepository,
    MetricRepository,
    NoteRepository,
    ProjectRepository,
    RunRepository,
    TagRepository,
)

STATIC_ROOT = Path(__file__).parent.parent / "static"
_resolver = EntityResolver()


def _group_to_response(group) -> dict:
    """Convert an ExperimentGroup ORM object to a GroupResponse-compatible dict."""
    return {
        "id": group.id,
        "name": group.name,
        "group_type": group.group_type,
        "description": group.description,
        "member_count": len(group.members),
        "members": [
            {"run_id": m.run_id, "role": m.role, "added_at": m.added_at}
            for m in group.members
        ],
        "created_at": group.created_at,
    }


def _decision_to_response(decision) -> dict:
    """Convert a ResearchDecision ORM object to a DecisionResponse-compatible dict."""
    return {
        "id": decision.id,
        "question": decision.question,
        "decision": decision.decision,
        "rationale": decision.rationale,
        "status": decision.status,
        "evidence": [
            {"run_id": e.run_id, "evidence_type": e.evidence_type}
            for e in decision.evidence_links
        ],
        "created_at": decision.created_at,
        "updated_at": decision.updated_at,
    }


def _failure_to_response(failure) -> dict:
    """Convert a FailureMemory ORM object to a FailureResponse-compatible dict."""
    return {
        "id": failure.id,
        "title": failure.title,
        "category": failure.failure_category,
        "symptom": failure.symptom,
        "root_cause": failure.root_cause,
        "attempt": failure.attempt,
        "result": failure.result,
        "retry_condition": failure.retry_condition,
        "run_id": failure.run_id,
        "status": failure.status,
        "created_at": failure.created_at,
        "updated_at": failure.updated_at,
    }


def _safe_static_resolve(requested_path: str, static_root: Path) -> Optional[Path]:
    """Resolve a static file path safely, preventing traversal attacks."""
    # Reject NUL bytes
    if "\x00" in requested_path:
        return None

    # Decode URL encoding
    decoded = urllib.parse.unquote(requested_path, errors="strict")

    # Reject encoded separators and traversal
    if ".." in decoded:
        return None
    if decoded.startswith("/") or decoded.startswith("\\"):
        return None
    if ":" in decoded and len(decoded) > 2:  # Windows drive letter
        return None

    # Build candidate path
    candidate = (static_root / decoded).resolve()
    resolved_root = static_root.resolve()

    # Enforce containment
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        return None

    # Only serve files, not directories
    if not candidate.is_file():
        return None

    return candidate


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage database lifecycle on startup/shutdown."""
    project_root = app.state.project_root
    from researchtrace.exceptions import SchemaIncompatibleError
    from researchtrace.storage.database import validate_schema_fully

    db_path = project_root / ".researchtrace" / "researchtrace.db"
    valid, issues = validate_schema_fully(db_path)
    if not valid:
        raise SchemaIncompatibleError(issues)
    db = ProjectDatabase(db_path)
    app.state.project_db = db
    yield
    db.dispose()
    app.state.project_db = None


def create_app(project_root: Path) -> FastAPI:
    """Create the FastAPI application."""
    application = FastAPI(
        title="ResearchTrace",
        description="The local-first black box for computational research.",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=_lifespan,
    )
    application.state.project_root = project_root
    application.state.project_db = None

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    @application.exception_handler(InvalidRunIdError)
    async def invalid_run_id_handler(_request: Request, exc: InvalidRunIdError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_run_id", "message": str(exc)}},
        )

    @application.exception_handler(RunNotFoundError)
    async def run_not_found_handler(_request: Request, exc: RunNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "run_not_found", "message": str(exc)}},
        )

    @application.exception_handler(AmbiguousRunIdError)
    async def ambiguous_run_id_handler(
        _request: Request,
        exc: AmbiguousRunIdError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "ambiguous_run_id",
                    "message": str(exc),
                    "candidate_count": exc.candidate_count,
                }
            },
        )

    _register_routes(application)
    return application


def _register_routes(application: FastAPI) -> None:
    """Register all API routes."""

    def _get_root() -> Path:
        root = getattr(application.state, "project_root", None)
        if root is None:
            raise HTTPException(500, "Project root not configured")
        return root

    def _get_db() -> ProjectDatabase:
        db = getattr(application.state, "project_db", None)
        if db is None:
            raise HTTPException(500, "Database not initialized")
        return db

    @application.get("/api/v1/health", response_model=HealthResponse)
    def health():
        return HealthResponse(version=__version__)

    @application.get("/api/v1/project", response_model=ProjectResponse)
    def get_project():
        sf = _get_db().session_factory
        with get_session(sf) as session:
            repo = ProjectRepository(session)
            project = repo.get()
            if not project:
                raise HTTPException(404, "No project found")
            return ProjectResponse(
                id=project.id,
                name=project.name,
                root_path=project.root_path,
                schema_version=project.schema_version,
            )

    @application.get("/api/v1/runs", response_model=RunListResponse)
    def list_runs(
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        status: Optional[str] = None,
        tag: Optional[str] = None,
    ):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                raise HTTPException(404, "No project found")

            run_repo = RunRepository(session)
            runs = run_repo.list_runs(
                project.id, limit=limit, status=status, tag=tag, offset=offset
            )
            total = run_repo.count(project.id, status=status, tag=tag)

            summaries = []
            for r in runs:
                # Get headline metrics
                metric_repo = MetricRepository(session)
                metrics = metric_repo.get_for_run(r.id)
                headline = {}
                for m in metrics:
                    if m.numeric_value is not None and len(headline) < 5:
                        headline[m.name] = m.numeric_value

                summaries.append(
                    RunSummary(
                        id=r.id,
                        name=r.name,
                        status=r.status,
                        display_command=r.display_command,
                        started_at=r.started_at,
                        finished_at=r.finished_at,
                        duration_ms=r.duration_ms,
                        exit_code=r.exit_code,
                        tags=[t.name for t in r.tags],
                        headline_metrics=headline,
                    )
                )

            return RunListResponse(runs=summaries, total=total, limit=limit, offset=offset)

    @application.get("/api/v1/runs/{run_id}", response_model=RunDetailResponse)
    def get_run(run_id: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            return _build_run_detail(session, run)

    @application.get("/api/v1/runs/{run_id}/metrics", response_model=list[MetricResponse])
    def get_run_metrics(run_id: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            metric_repo = MetricRepository(session)
            metrics = metric_repo.get_for_run(run.id)
            return [
                MetricResponse(
                    id=m.id,
                    name=m.name,
                    numeric_value=m.numeric_value,
                    text_value=m.text_value,
                    step=m.step,
                    epoch=m.epoch,
                    unit=m.unit,
                    direction=m.direction,
                    source_type=m.source_type,
                    source_reference=m.source_reference,
                    confidence=m.confidence,
                )
                for m in metrics
            ]

    @application.get("/api/v1/runs/{run_id}/artifacts", response_model=list[ArtifactResponse])
    def get_run_artifacts(run_id: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            art_repo = ArtifactRepository(session)
            artifacts = art_repo.get_for_run(run.id)
            return [
                ArtifactResponse(
                    id=art.id,
                    original_relative_path=art.original_relative_path,
                    size_bytes=art.size_bytes,
                    mime_type=art.mime_type,
                    artifact_kind=art.artifact_kind,
                    storage_mode=art.storage_mode,
                    role=ra.role,
                    change_type=ra.change_type,
                    classification=art.classification,
                    content_risk=art.content_risk,
                    scan_status=art.scan_status,
                    policy_decision=art.policy_decision,
                    decision_reason=art.decision_reason,
                )
                for ra, art in artifacts
            ]

    @application.get("/api/v1/runs/{run_id}/files", response_model=list[FileChangeResponse])
    def get_run_files(run_id: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            fc_repo = FileChangeRepository(session)
            changes = fc_repo.get_for_run(run.id)
            return [
                FileChangeResponse(
                    id=fc.id,
                    relative_path=fc.relative_path,
                    change_type=fc.change_type,
                    before_fingerprint=fc.before_fingerprint,
                    after_fingerprint=fc.after_fingerprint,
                )
                for fc in changes
            ]

    @application.get("/api/v1/runs/{run_id}/logs")
    def get_run_logs_query(
        run_id: str,
        stream: str = Query("stdout"),
        offset: int = Query(0, ge=0),
        limit: int = Query(1000, ge=1, le=50000),
        tail: Optional[int] = Query(None, ge=1, le=10000),
        search: Optional[str] = Query(None),
    ):
        if stream not in ("stdout", "stderr"):
            raise HTTPException(400, "stream must be 'stdout' or 'stderr'")

        db = _get_db()
        with get_session(db.session_factory) as session:
            run = resolve_run_id(session, run_id)
            from researchtrace.services.log_service import LogService

            return LogService(_get_root()).read(
                session,
                run_id=run.id,
                stream=stream,
                offset=offset,
                limit=limit,
                tail=tail,
                search=search,
            )

    @application.get("/api/v1/runs/{run_id}/logs/{stream}")
    def get_run_logs(run_id: str, stream: str):
        if stream not in ("stdout", "stderr"):
            raise HTTPException(400, "Stream must be 'stdout' or 'stderr'")
        db = _get_db()
        with get_session(db.session_factory) as session:
            run = resolve_run_id(session, run_id)
            from researchtrace.services.log_service import LogService

            payload = LogService(_get_root()).read(
                session,
                run_id=run.id,
                stream=stream,
                offset=0,
                limit=50000,
                tail=None,
                search=None,
            )
            content = "\n".join(payload["lines"])
            if content:
                content += "\n"
            return {
                "content": content,
                "redacted": True,
                "size": len(content.encode("utf-8")),
                "truncated": bool(payload["has_more"]),
                "warnings": payload["warnings"],
            }

    @application.get("/api/v1/compare", response_model=CompareResponse)
    def compare_runs(
        ids: str = Query(..., description="Comma-separated run IDs"),
    ):
        run_ids = ids.split(",")
        if len(run_ids) < 2 or len(run_ids) > 4:
            raise HTTPException(400, "Provide 2-4 run IDs")

        sf = _get_db().session_factory
        with get_session(sf) as session:
            details = []
            runs_objs = []
            for rid in run_ids:
                run = resolve_run_id(session, rid)
                details.append(_build_run_detail(session, run))
                runs_objs.append(run)

            from researchtrace.services.comparison_service import ComparisonService

            comparison_service = ComparisonService(session)
            dto = comparison_service.compare(runs_objs)

            return CompareResponse(
                runs=details,
                comparison={
                    "schema_version": dto.schema_version,
                    "command_diff": dto.command_diff.model_dump() if dto.command_diff else None,
                    "git_diff": dto.git_diff.model_dump() if dto.git_diff else None,
                    "environment_diff": dto.environment_diff.model_dump() if dto.environment_diff else None,
                    "resource_diff": dto.resource_diff.model_dump() if dto.resource_diff else None,
                    "scalar_metric_diff": [s.model_dump() for s in dto.scalar_metric_diff],
                    "series_diff": [s.model_dump() for s in dto.series_diff],
                    "conflict_diff": dto.conflict_diff,
                    "file_diff": [f.model_dump() for f in dto.file_diff],
                    "artifact_diff": [a.model_dump() for a in dto.artifact_diff],
                    "privacy_diff": [p.model_dump() for p in dto.privacy_diff],
                    "notes_tags_diff": [n.model_dump() for n in dto.notes_tags_diff],
                    "lineage_diff": dto.lineage_diff.model_dump() if dto.lineage_diff else None,
                    "research_decision_diff": [r.model_dump() for r in dto.research_decision_diff],
                    "warnings": dto.warnings,
                },
            )

    @application.get("/api/v1/reports/weekly", response_model=ReportResponse)
    def weekly_report(
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        tag: Optional[str] = None,
        report_format: str = Query("markdown", alias="format", description="Report format: markdown, json, html"),
    ):
        # Validate format
        valid_formats = {"markdown", "json", "html"}
        if report_format not in valid_formats:
            raise HTTPException(
                422,
                detail={"error": {"code": "invalid_format", "message": f"Invalid format: {report_format}. Must be one of: {', '.join(sorted(valid_formats))}"}}
            )

        sf = _get_db().session_factory
        with get_session(sf) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                raise HTTPException(404, "No project found")

            end_dt = datetime.now(timezone.utc)
            start_dt = end_dt - timedelta(days=7)
            if from_date:
                start_dt = datetime.strptime(from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if to_date:
                end_dt = (
                    datetime.strptime(to_date, "%Y-%m-%d")
                    .replace(tzinfo=timezone.utc)
                    .replace(hour=23, minute=59, second=59)
                )

            from researchtrace.reporting.weekly_report import generate_weekly_report

            content = generate_weekly_report(session, project.id, start_dt, end_dt, report_format, tag)

            return ReportResponse(
                report_type="weekly",
                start_date=start_dt,
                end_date=end_dt,
                format=report_format,
                content=content,
            )

    @application.post("/api/v1/runs/{run_id}/notes", response_model=NoteResponse)
    def add_note(run_id: str, request: NoteCreateRequest):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            note_repo = NoteRepository(session)
            note = note_repo.add(run_id=run.id, body=request.body, kind=request.kind)
            return NoteResponse(
                id=note.id,
                run_id=note.run_id,
                kind=note.kind,
                body=note.body,
                created_at=note.created_at,
                updated_at=note.updated_at,
            )

    @application.patch("/api/v1/notes/{note_id}", response_model=NoteResponse)
    def update_note(note_id: str, request: NoteUpdateRequest):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            note_repo = NoteRepository(session)
            note = note_repo.get(note_id)
            if not note:
                raise HTTPException(404, f"Note '{note_id}' not found")

            note_repo.update(note, request.body)
            return NoteResponse(
                id=note.id,
                run_id=note.run_id,
                kind=note.kind,
                body=note.body,
                created_at=note.created_at,
                updated_at=note.updated_at,
            )

    @application.delete("/api/v1/notes/{note_id}")
    def delete_note(note_id: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            note_repo = NoteRepository(session)
            note = note_repo.get(note_id)
            if not note:
                raise HTTPException(404, f"Note '{note_id}' not found")
            note_repo.delete(note)
            return {"status": "deleted"}

    @application.post("/api/v1/runs/{run_id}/tags")
    def add_tag(run_id: str, request: TagRequest):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            tag_repo = TagRepository(session)
            tag_repo.add_to_run(run, request.tag)
            return {"status": "added", "tag": request.tag}

    @application.delete("/api/v1/runs/{run_id}/tags/{tag}")
    def remove_tag(run_id: str, tag: str):
        sf = _get_db().session_factory
        with get_session(sf) as session:
            run = resolve_run_id(session, run_id)
            tag_repo = TagRepository(session)
            removed = tag_repo.remove_from_run(run, tag)
            if not removed:
                raise HTTPException(404, "Tag not found on run")
            return {"status": "removed", "tag": tag}

    @application.get("/api/v1/settings", response_model=SettingsResponse)
    def get_settings():
        root = _get_root()
        config = load_config(root)
        return SettingsResponse(
            project_name=config.name,
            project_root=str(root),
            ignore_patterns=config.capture.ignore.patterns,
            artifact_max_bytes=config.capture.artifact_max_bytes,
            redact_logs=config.capture.redact_logs,
            language=config.web.language,
            host=config.web.host,
            port=config.web.port,
        )

    @application.get("/api/v1/artifacts/{artifact_id}/content")
    def get_artifact_content(artifact_id: str):
        """Get artifact content for preview."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError

        root = _get_root()
        db = _get_db()
        with get_session(db.session_factory) as session:
            try:
                artifact = resolve_artifact_id(session, artifact_id)
            except InvalidArtifactIdError:
                raise HTTPException(422, detail={"error": {"code": "invalid_artifact_id", "message": "Invalid artifact ID format"}})
            except ArtifactNotFoundError:
                raise HTTPException(404, detail={"error": {"code": "artifact_not_found", "message": f"Artifact not found: {artifact_id[:12]}"}})
            except AmbiguousArtifactIdError:
                raise HTTPException(409, detail={"error": {"code": "ambiguous_artifact_id", "message": f"Ambiguous artifact prefix: multiple matches"}})

            if not artifact.object_store_path:
                raise HTTPException(404, detail={"error": {"code": "artifact_content_not_found", "message": "Artifact has no content"}})

            file_path = root / ".researchtrace" / "objects" / artifact.object_store_path
            if not file_path.exists():
                raise HTTPException(404, detail={"error": {"code": "artifact_file_not_found", "message": "Artifact file not found in store"}})

            # Security: verify path is within object store
            try:
                file_path.resolve().relative_to((root / ".researchtrace" / "objects").resolve())
            except ValueError:
                raise HTTPException(403, detail={"error": {"code": "access_denied", "message": "Access denied"}})

            # Limit preview size
            if artifact.size_bytes > 5 * 1024 * 1024:  # 5MB
                raise HTTPException(413, detail={"error": {"code": "file_too_large", "message": "File too large for preview"}})

            mime = artifact.mime_type or "application/octet-stream"
            content = file_path.read_bytes()

            if mime.startswith("text/") or mime == "application/json":
                return {
                    "content": content.decode("utf-8", errors="replace"),
                    "mime_type": mime,
                    "size": len(content),
                }
            elif mime.startswith("image/"):
                import base64

                return {
                    "content": base64.b64encode(content).decode(),
                    "mime_type": mime,
                    "size": len(content),
                    "encoding": "base64",
                }
            else:
                raise HTTPException(415, f"Preview not supported for {mime}")

    @application.get("/api/v1/artifacts/{artifact_id}/download")
    def download_artifact(artifact_id: str):
        """Download an artifact file."""
        from fastapi.responses import FileResponse
        from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError

        root = _get_root()
        db = _get_db()
        with get_session(db.session_factory) as session:
            try:
                artifact = resolve_artifact_id(session, artifact_id)
            except InvalidArtifactIdError:
                raise HTTPException(422, detail={"error": {"code": "invalid_artifact_id", "message": "Invalid artifact ID format"}})
            except ArtifactNotFoundError:
                raise HTTPException(404, detail={"error": {"code": "artifact_not_found", "message": f"Artifact not found: {artifact_id[:12]}"}})
            except AmbiguousArtifactIdError:
                raise HTTPException(409, detail={"error": {"code": "ambiguous_artifact_id", "message": f"Ambiguous artifact prefix: multiple matches"}})

            if not artifact.object_store_path:
                raise HTTPException(404, detail={"error": {"code": "artifact_content_not_found", "message": "Artifact has no content"}})

            file_path = root / ".researchtrace" / "objects" / artifact.object_store_path
            if not file_path.exists():
                raise HTTPException(404, detail={"error": {"code": "artifact_file_not_found", "message": "Artifact file not found in store"}})

            # Security check
            try:
                file_path.resolve().relative_to((root / ".researchtrace" / "objects").resolve())
            except ValueError:
                raise HTTPException(403, detail={"error": {"code": "access_denied", "message": "Access denied"}})

            filename = Path(artifact.original_relative_path).name
            return FileResponse(
                path=str(file_path),
                media_type=artifact.mime_type or "application/octet-stream",
                filename=filename,
            )

    # Research: Experiment Groups
    @application.get("/api/v1/groups", response_model=GroupListResponse)
    def list_groups(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        from researchtrace.storage.research_repository import ExperimentGroupRepository
        db = _get_db()
        with get_session(db.session_factory) as session:
            repo = ExperimentGroupRepository(session)
            all_groups = repo.get_all()
            total = len(all_groups)
            start = (page - 1) * page_size
            end = start + page_size
            page_groups = all_groups[start:end]
            total_pages = max(1, (total + page_size - 1) // page_size)
            return GroupListResponse(
                data=[GroupResponse(**_group_to_response(g)) for g in page_groups],
                pagination=PaginationMeta(
                    total=total, page=page, page_size=page_size, total_pages=total_pages,
                ),
            )

    @application.get("/api/v1/groups/{group_id}", response_model=GroupResponse)
    def get_group(group_id: str):
        db = _get_db()
        with get_session(db.session_factory) as session:
            group = _resolver.resolve_group(session, group_id)
            return GroupResponse(**_group_to_response(group))

    # Research: Decisions
    @application.get("/api/v1/decisions", response_model=DecisionListResponse)
    def list_decisions(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        from researchtrace.storage.research_repository import ResearchDecisionRepository
        db = _get_db()
        with get_session(db.session_factory) as session:
            repo = ResearchDecisionRepository(session)
            all_decisions = repo.get_all()
            total = len(all_decisions)
            start = (page - 1) * page_size
            end = start + page_size
            page_decisions = all_decisions[start:end]
            total_pages = max(1, (total + page_size - 1) // page_size)
            return DecisionListResponse(
                data=[DecisionResponse(**_decision_to_response(d)) for d in page_decisions],
                pagination=PaginationMeta(
                    total=total, page=page, page_size=page_size, total_pages=total_pages,
                ),
            )

    @application.get("/api/v1/decisions/{decision_id}", response_model=DecisionResponse)
    def get_decision(decision_id: str):
        db = _get_db()
        with get_session(db.session_factory) as session:
            decision = _resolver.resolve_decision(session, decision_id)
            return DecisionResponse(**_decision_to_response(decision))

    # Research: Failure Memory
    @application.get("/api/v1/failures", response_model=FailureListResponse)
    def list_failures(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        from researchtrace.storage.research_repository import FailureMemoryRepository
        db = _get_db()
        with get_session(db.session_factory) as session:
            repo = FailureMemoryRepository(session)
            all_failures = repo.get_all()
            total = len(all_failures)
            start = (page - 1) * page_size
            end = start + page_size
            page_failures = all_failures[start:end]
            total_pages = max(1, (total + page_size - 1) // page_size)
            return FailureListResponse(
                data=[FailureResponse(**_failure_to_response(f)) for f in page_failures],
                pagination=PaginationMeta(
                    total=total, page=page, page_size=page_size, total_pages=total_pages,
                ),
            )

    @application.get("/api/v1/failures/{failure_id}", response_model=FailureResponse)
    def get_failure(failure_id: str):
        db = _get_db()
        with get_session(db.session_factory) as session:
            failure = _resolver.resolve_failure(session, failure_id)
            return FailureResponse(**_failure_to_response(failure))

    # --- Groups CRUD ---
    @application.post("/api/v1/groups", response_model=GroupResponse)
    def create_group(body: GroupCreate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            group = svc.create_group(
                name=body.name,
                group_type=body.group_type,
                description=body.description,
            )
            return GroupResponse(**_group_to_response(group))

    @application.patch("/api/v1/groups/{group_id}", response_model=GroupResponse)
    def update_group(group_id: str, body: GroupUpdate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            group = _resolver.resolve_group(session, group_id)
            svc = ResearchService(session)
            if body.name is not None:
                group.name = body.name
            if body.description is not None:
                group.description = body.description
            session.flush()
            return GroupResponse(**_group_to_response(group))

    @application.delete("/api/v1/groups/{group_id}")
    def delete_group(group_id: str):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            group = _resolver.resolve_group(session, group_id)
            session.delete(group)
            session.flush()
            return {"status": "deleted"}

    @application.post("/api/v1/groups/{group_id}/runs/{run_id}")
    def add_run_to_group(group_id: str, run_id: str):
        from researchtrace.services.research_service import ResearchService
        from researchtrace.services.run_resolver import resolve_run_id
        db = _get_db()
        with get_session(db.session_factory) as session:
            group = _resolver.resolve_group(session, group_id)
            svc = ResearchService(session)
            run = resolve_run_id(session, run_id)
            svc.add_run_to_group(group.id, run.id)
            return {"status": "added"}

    @application.delete("/api/v1/groups/{group_id}/runs/{run_id}")
    def remove_run_from_group(group_id: str, run_id: str):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            group = _resolver.resolve_group(session, group_id)
            svc = ResearchService(session)
            if not svc.remove_run_from_group(group.id, run_id):
                raise HTTPException(404, "Run not found in group")
            return {"status": "removed"}

    # --- Decisions CRUD ---
    @application.post("/api/v1/decisions", response_model=DecisionResponse)
    def create_decision(body: DecisionCreate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            decision = svc.create_decision(
                question=body.question,
                decision=body.decision,
                rationale=body.rationale,
            )
            return DecisionResponse(**_decision_to_response(decision))

    @application.patch("/api/v1/decisions/{decision_id}", response_model=DecisionResponse)
    def update_decision(decision_id: str, body: DecisionUpdate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            decision = _resolver.resolve_decision(session, decision_id)
            for field in ("question", "decision", "rationale", "status"):
                value = getattr(body, field, None)
                if value is not None:
                    setattr(decision, field, value)
            session.flush()
            return DecisionResponse(**_decision_to_response(decision))

    @application.delete("/api/v1/decisions/{decision_id}")
    def delete_decision(decision_id: str):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            decision = _resolver.resolve_decision(session, decision_id)
            session.delete(decision)
            session.flush()
            return {"status": "deleted"}

    @application.post("/api/v1/decisions/{decision_id}/evidence/{run_id}")
    def link_decision_evidence(decision_id: str, run_id: str):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            svc.link_evidence(decision_id, run_id)
            return {"status": "linked"}

    @application.delete("/api/v1/decisions/{decision_id}/evidence/{run_id}")
    def unlink_decision_evidence(decision_id: str, run_id: str):
        """Remove evidence link between decision and run."""
        from researchtrace.services.research_service import ResearchService

        db = _get_db()
        with get_session(db.session_factory) as session:
            removed = ResearchService(session).unlink_evidence(decision_id, run_id)
            return {
                "schema_version": 1,
                "status": "unlinked" if removed else "already_unlinked",
            }

    # --- Failures CRUD ---
    @application.post("/api/v1/failures", response_model=FailureResponse)
    def create_failure(body: FailureCreate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            kwargs = body.model_dump(exclude={"category"}, exclude_none=True)
            failure = svc.create_failure(
                category=body.category,
                **kwargs,
            )
            return FailureResponse(**_failure_to_response(failure))

    @application.patch("/api/v1/failures/{failure_id}", response_model=FailureResponse)
    def update_failure(failure_id: str, body: FailureUpdate):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            failure = _resolver.resolve_failure(session, failure_id)
            update_data = body.model_dump(exclude_unset=True)
            # Map DTO field 'category' to ORM field 'failure_category'
            if "category" in update_data:
                update_data["failure_category"] = update_data.pop("category")
            for key, value in update_data.items():
                if value is not None and hasattr(failure, key):
                    setattr(failure, key, value)
            failure.updated_at = datetime.now(timezone.utc)
            session.flush()
            return FailureResponse(**_failure_to_response(failure))

    @application.delete("/api/v1/failures/{failure_id}")
    def delete_failure(failure_id: str):
        from researchtrace.services.research_service import ResearchService
        db = _get_db()
        with get_session(db.session_factory) as session:
            failure = _resolver.resolve_failure(session, failure_id)
            session.delete(failure)
            session.flush()
            return {"status": "deleted"}

    # Privacy routes registered via privacy_endpoints module
    from researchtrace.api.privacy_endpoints import register_privacy_routes
    register_privacy_routes(application, lambda: _get_db(), lambda: _get_root())

    # Storage endpoints
    @application.get("/api/v1/storage/stats")
    def storage_stats():
        root = _get_root()
        from researchtrace.services.storage_service import StorageService
        svc = StorageService(root)
        return svc.stats()

    @application.post("/api/v1/storage/gc-plan")
    def storage_gc_plan():
        root = _get_root()
        from researchtrace.services.storage_service import StorageService
        svc = StorageService(root)
        return svc.plan_gc()

    @application.post("/api/v1/storage/gc")
    def storage_gc(body: dict):
        if not body.get("confirm"):
            raise HTTPException(400, detail={"error": {"code": "confirmation_required", "message": "confirm=true required"}})
        root = _get_root()
        from researchtrace.services.storage_service import StorageService
        svc = StorageService(root)

        # Check for running runs
        if svc._count_running_runs() > 0:
            raise HTTPException(409, detail={"error": {"code": "running_run_detected", "message": "Cannot GC while runs are executing"}})

        result = svc.execute_gc(confirm=True, dry_run=False)
        if result.get("status") == "error":
            raise HTTPException(500, detail={"error": {"code": result["error"], "message": result.get("message", "")}})
        return result

    @application.post("/api/v1/storage/vacuum")
    def storage_vacuum(body: dict):
        """Vacuum the database."""
        if not body.get("confirm"):
            raise HTTPException(400, detail={"error": {"code": "confirmation_required", "message": "confirm=true required"}})
        root = _get_root()
        from researchtrace.services.storage_service import StorageService
        svc = StorageService(root)
        result = svc.vacuum(confirm=True)

        if result.get("status") == "error":
            code = result.get("error", "vacuum_failed")
            if code == "running_run_detected":
                raise HTTPException(409, detail={"error": {"code": code, "message": result.get("message", "")}})
            raise HTTPException(500, detail={"error": {"code": code, "message": result.get("message", "")}})
        return result

    @application.get("/api/v1/storage/orphans")
    def storage_orphans():
        """Find orphaned database records and objects."""
        root = _get_root()
        from researchtrace.services.storage_service import StorageService
        svc = StorageService(root)
        return svc.find_orphans()

    # Catch-all SPA route — must be registered AFTER all API routes
    @application.get("/api/v1/doctor")
    def doctor_check():
        """Run health diagnostics and return structured results."""
        root = _get_root()
        from researchtrace.services.doctor_service import DoctorService
        from datetime import datetime, timezone

        svc = DoctorService(root)
        checks_raw = svc.run_checks(repair=False)

        # Map to formal DTO
        checks = []
        overall = "healthy"
        warnings = []
        for c in checks_raw:
            status = c.get("status", "unknown")
            if status == "error":
                overall = "unhealthy"
            elif status == "warning" and overall != "unhealthy":
                overall = "degraded"
                warnings.append(c.get("message", ""))

            checks.append({
                "code": c.get("name", "").lower().replace(" ", "_"),
                "status": status,
                "message": c.get("message", ""),
                "details": c.get("details"),
                "repairable": c.get("repairable", False),
            })

        return {
            "schema_version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "overall_status": overall,
            "checks": checks,
            "warnings": warnings,
        }

    # Catch-all SPA route — must be registered AFTER all API routes
    @application.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # API paths must never fall through to SPA — return JSON 404
        if full_path.startswith("api") or full_path.startswith("/api"):
            raise HTTPException(
                status_code=404,
                detail={"error": {"code": "api_not_found", "message": f"API endpoint not found: /{full_path}"}},
            )

        static_dir = STATIC_ROOT
        if not static_dir.exists():
            raise HTTPException(status_code=404, detail="Frontend not built")

        # Try to serve a static file
        resolved = _safe_static_resolve(full_path, static_dir)
        if resolved:
            return FileResponse(path=str(resolved))

        # For non-API routes without file extensions, serve index.html (SPA fallback)
        if "." not in full_path.split("/")[-1]:
            index = static_dir / "index.html"
            if index.exists():
                return FileResponse(path=str(index))

        raise HTTPException(status_code=404, detail="Not found")


def _build_run_detail(session, run) -> RunDetailResponse:
    """Build a RunDetailResponse from a Run object."""
    import json

    resource_summary = None
    if run.resource_summary:
        try:
            resource_summary = json.loads(run.resource_summary)
        except (json.JSONDecodeError, TypeError):
            pass

    capture_warnings = None
    if run.capture_warnings:
        try:
            capture_warnings = json.loads(run.capture_warnings)
        except (json.JSONDecodeError, TypeError):
            pass

    git_info = None
    if run.git_snapshot:
        gs = run.git_snapshot
        git_info = {
            "branch": gs.branch,
            "commit_sha": gs.commit_sha,
            "commit_subject": gs.commit_subject,
            "repository_dirty": gs.repository_dirty,
            "remote_url_redacted": gs.remote_url_redacted,
        }

    env_info = None
    if run.environment_snapshot:
        es = run.environment_snapshot
        pkgs = None
        hw = None
        gpu = None
        try:
            pkgs = json.loads(es.installed_packages) if es.installed_packages else None
        except Exception as e:
            logging.getLogger(__name__).debug("Failed to parse installed_packages JSON: %s", e)
        try:
            hw = json.loads(es.hardware) if es.hardware else None
        except Exception as e:
            logging.getLogger(__name__).debug("Failed to parse hardware JSON: %s", e)
        try:
            gpu = json.loads(es.gpu) if es.gpu else None
        except Exception as e:
            logging.getLogger(__name__).debug("Failed to parse gpu JSON: %s", e)
        env_info = {
            "python_version": es.python_version,
            "platform": es.platform,
            "architecture": es.architecture,
            "hostname_hash": es.hostname_hash,
            "installed_packages": pkgs,
            "hardware": hw,
            "gpu": gpu,
        }

    # Metrics
    from researchtrace.storage.repositories import (
        MetricRepository,
        MetricSeriesRepository,
        ArtifactRepository,
        FileChangeRepository,
        NoteRepository,
    )

    metric_repo = MetricRepository(session)
    metrics = [
        {
            "id": m.id,
            "name": m.name,
            "numeric_value": m.numeric_value,
            "text_value": m.text_value,
            "step": m.step,
            "epoch": m.epoch,
            "unit": m.unit,
            "direction": m.direction,
            "source_type": m.source_type,
            "source_reference": m.source_reference,
            "confidence": m.confidence,
        }
        for m in metric_repo.get_for_run(run.id)
    ]

    # Metric Series (Evidence Model v2)
    series_repo = MetricSeriesRepository(session)
    series_list = series_repo.get_for_run(run.id)
    metric_series_data = []
    for s in series_list:
        points_data = []
        for p in s.points:
            evidence_data = []
            for e in p.evidence:
                evidence_data.append({
                    "source_type": e.source_type,
                    "source_reference": e.source_reference,
                    "confidence": e.confidence,
                })
            points_data.append({
                "step": p.step,
                "epoch": p.epoch,
                "numeric_value": p.numeric_value,
                "text_value": p.text_value,
                "conflict_status": p.conflict_status,
                "evidence": evidence_data,
            })
        metric_series_data.append({
            "name": s.name,
            "unit": s.unit,
            "direction": s.direction,
            "value_type": s.value_type,
            "points": points_data,
        })

    # Artifacts
    art_repo = ArtifactRepository(session)
    artifacts_raw = art_repo.get_for_run(run.id)
    artifacts = [
        {
            "id": art.id,
            "original_relative_path": art.original_relative_path,
            "size_bytes": art.size_bytes,
            "mime_type": art.mime_type,
            "artifact_kind": art.artifact_kind,
            "storage_mode": art.storage_mode,
            "role": ra.role,
            "change_type": ra.change_type,
            "classification": art.classification,
            "content_risk": art.content_risk,
            "scan_status": art.scan_status,
            "policy_decision": art.policy_decision,
            "decision_reason": art.decision_reason,
        }
        for ra, art in artifacts_raw
    ]

    # File changes
    fc_repo = FileChangeRepository(session)
    file_changes = [
        {
            "id": fc.id,
            "relative_path": fc.relative_path,
            "change_type": fc.change_type,
            "before_fingerprint": fc.before_fingerprint,
            "after_fingerprint": fc.after_fingerprint,
        }
        for fc in fc_repo.get_for_run(run.id)
    ]

    # Notes
    note_repo = NoteRepository(session)
    notes = [
        {
            "id": n.id,
            "run_id": n.run_id,
            "kind": n.kind,
            "body": n.body,
            "created_at": n.created_at,
            "updated_at": n.updated_at,
        }
        for n in note_repo.get_for_run(run.id)
    ]

    # Final metric selections
    from researchtrace.services.metric_selection import select_final_point

    final_selections = []
    for s in series_list:
        point_dicts = [
            {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
             "numeric_value": p.numeric_value, "text_value": p.text_value,
             "conflict_status": p.conflict_status,
             "recorded_at": str(p.recorded_at) if p.recorded_at else None}
            for p in s.points
        ]
        selection = select_final_point(point_dicts, name=s.name)
        final_selections.append({
            "name": selection.name,
            "final_status": "ambiguous" if selection.has_conflicts else "resolved",
            "final_value": selection.final_value,
            "final_step": selection.final_step,
            "final_epoch": selection.final_epoch,
            "selection_reason": selection.selection_reason,
            "point_count": selection.point_count,
            "has_conflicts": selection.has_conflicts,
        })

    return RunDetailResponse(
        id=run.id,
        name=run.name,
        status=run.status,
        command_json=run.command_json,
        display_command=run.display_command,
        cwd=run.cwd,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        exit_code=run.exit_code,
        parent_run_id=run.parent_run_id,
        replay_of_run_id=run.replay_of_run_id,
        resource_summary=resource_summary,
        capture_warnings=capture_warnings,
        git=git_info,
        environment=env_info,
        metrics=metrics,
        metric_series=metric_series_data,
        final_selections=final_selections,
        artifacts=artifacts,
        file_changes=file_changes,
        notes=notes,
        tags=[t.name for t in run.tags],
    )
