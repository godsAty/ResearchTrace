"""Pydantic schemas for the ResearchTrace API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str


class ProjectResponse(BaseModel):
    id: str
    name: str
    root_path: str
    schema_version: int


class RunSummary(BaseModel):
    id: str
    name: Optional[str] = None
    status: str
    display_command: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    exit_code: Optional[int] = None
    tags: list[str] = Field(default_factory=list)
    headline_metrics: dict[str, float] = Field(default_factory=dict)


class RunListResponse(BaseModel):
    runs: list[RunSummary]
    total: int
    limit: int
    offset: int


class GitInfoSchema(BaseModel):
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    commit_subject: Optional[str] = None
    repository_dirty: Optional[bool] = None
    remote_url_redacted: Optional[str] = None


class EnvironmentInfoSchema(BaseModel):
    python_version: Optional[str] = None
    platform: Optional[str] = None
    architecture: Optional[str] = None
    hostname_hash: Optional[str] = None
    installed_packages: Optional[list[dict[str, str]]] = None
    hardware: Optional[dict[str, Any]] = None
    gpu: Optional[dict[str, Any]] = None


class MetricResponse(BaseModel):
    id: str
    name: str
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    step: Optional[int] = None
    epoch: Optional[int] = None
    unit: Optional[str] = None
    direction: Optional[str] = None
    source_type: str
    source_reference: Optional[str] = None
    confidence: Optional[float] = None


class ArtifactResponse(BaseModel):
    id: str
    original_relative_path: str
    size_bytes: int
    mime_type: Optional[str] = None
    artifact_kind: str
    storage_mode: str
    role: Optional[str] = None
    change_type: Optional[str] = None
    # Privacy fields
    classification: Optional[str] = None
    content_risk: Optional[str] = None
    scan_status: Optional[str] = None
    policy_decision: Optional[str] = None
    decision_reason: Optional[str] = None


class FileChangeResponse(BaseModel):
    id: str
    relative_path: str
    change_type: str
    before_fingerprint: Optional[str] = None
    after_fingerprint: Optional[str] = None


class NoteResponse(BaseModel):
    id: str
    run_id: Optional[str] = None
    kind: str
    body: str
    created_at: datetime
    updated_at: Optional[datetime] = None


class NoteCreateRequest(BaseModel):
    body: str
    kind: str = "general"


class NoteUpdateRequest(BaseModel):
    body: str


class TagRequest(BaseModel):
    tag: str


class MetricEvidenceSchema(BaseModel):
    source_type: str
    source_reference: Optional[str] = None
    confidence: Optional[float] = None


class MetricPointSchema(BaseModel):
    step: Optional[int] = None
    epoch: Optional[int] = None
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    conflict_status: str = "none"
    evidence: list[MetricEvidenceSchema] = Field(default_factory=list)


class MetricSeriesSchema(BaseModel):
    name: str
    unit: Optional[str] = None
    direction: Optional[str] = None
    value_type: str = "numeric"
    points: list[MetricPointSchema] = Field(default_factory=list)


class RunDetailResponse(BaseModel):
    id: str
    name: Optional[str] = None
    status: str
    command_json: Optional[str] = None
    display_command: Optional[str] = None
    cwd: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    exit_code: Optional[int] = None
    parent_run_id: Optional[str] = None
    replay_of_run_id: Optional[str] = None
    resource_summary: Optional[dict[str, Any]] = None
    capture_warnings: Optional[list[str]] = None
    git: Optional[GitInfoSchema] = None
    environment: Optional[EnvironmentInfoSchema] = None
    metrics: list[MetricResponse] = Field(default_factory=list)
    metric_series: list[MetricSeriesSchema] = Field(default_factory=list)
    final_selections: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[ArtifactResponse] = Field(default_factory=list)
    file_changes: list[FileChangeResponse] = Field(default_factory=list)
    notes: list[NoteResponse] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class CompareResponse(BaseModel):
    runs: list[RunDetailResponse]
    comparison: Optional[dict[str, Any]] = None


class ReportResponse(BaseModel):
    report_type: str
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    format: str
    content: str


class SettingsResponse(BaseModel):
    project_name: str
    project_root: str
    ignore_patterns: list[str]
    artifact_max_bytes: int
    redact_logs: bool
    language: str
    host: str
    port: int


class ErrorResponse(BaseModel):
    detail: str
