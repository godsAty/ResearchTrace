"""SQLAlchemy domain models for ResearchTrace."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, CHAR

from researchtrace.domain.enums import (
    ArtifactKind,
    ChangeType,
    MetricSourceType,
    NoteKind,
    RunStatus,
    StorageMode,
)


def _utc_now() -> datetime:
    """Return the current UTC time as a timezone-aware datetime."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all ResearchTrace models."""
    pass


class GUID(TypeDecorator):
    """Platform-independent GUID type. Uses CHAR(32) for SQLite."""
    impl = CHAR
    cache_ok = True

    def __init__(self) -> None:
        super().__init__(length=32)

    def process_bind_param(self, value: str | None, dialect: object) -> str | None:
        if value is not None:
            return value.replace("-", "")
        return value

    def process_result_value(self, value: str | None, dialect: object) -> str | None:
        if value is not None:
            return str(uuid.UUID(value))
        return value


class UTCDateTime(TypeDecorator):
    """DateTime type that ensures UTC timezone is preserved through SQLite round-trips."""
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is not None:
            # Ensure we store as UTC
            if value.tzinfo is not None:
                value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is not None:
            # SQLite returns naive datetimes — attach UTC
            return value.replace(tzinfo=timezone.utc)
        return value


def generate_id() -> str:
    """Generate a new UUID string."""
    return str(uuid.uuid4())


class Project(Base):
    """A ResearchTrace project."""
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    root_path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now, onupdate=_utc_now)
    schema_version: Mapped[int] = mapped_column(Integer, default=1)

    runs: Mapped[list[Run]] = relationship("Run", back_populates="project")
    reports: Mapped[list[Report]] = relationship("Report", back_populates="project")


class Run(Base):
    """A single experiment run."""
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    project_id: Mapped[str] = mapped_column(GUID(), ForeignKey("projects.id"), nullable=False, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=RunStatus.CREATED.value, index=True)
    command_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    display_command: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cwd: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    exit_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    parent_run_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=True)
    replay_of_run_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=True)
    git_snapshot_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("git_snapshots.id"), nullable=True)
    environment_snapshot_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("environment_snapshots.id"), nullable=True)
    stdout_artifact_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    stderr_artifact_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    resource_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    capture_warnings: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    # Lifecycle fields
    phase: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    owner_pid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    owner_started_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    timeout_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    termination_signal: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    project: Mapped[Project] = relationship("Project", back_populates="runs")
    git_snapshot: Mapped[Optional[GitSnapshot]] = relationship("GitSnapshot", foreign_keys=[git_snapshot_id])
    environment_snapshot: Mapped[Optional[EnvironmentSnapshot]] = relationship("EnvironmentSnapshot", foreign_keys=[environment_snapshot_id])
    metrics: Mapped[list[Metric]] = relationship("Metric", back_populates="run")
    run_artifacts: Mapped[list[RunArtifact]] = relationship("RunArtifact", back_populates="run")
    file_changes: Mapped[list[FileChange]] = relationship("FileChange", back_populates="run")
    notes: Mapped[list[Note]] = relationship("Note", back_populates="run")
    tags: Mapped[list[Tag]] = relationship("Tag", secondary="run_tags", back_populates="runs")


class GitSnapshot(Base):
    """Snapshot of Git state at run time."""
    __tablename__ = "git_snapshots"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    branch: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    commit_subject: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    repository_dirty: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    tracked_diff_artifact_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    untracked_file_manifest: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    remote_url_redacted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)


class EnvironmentSnapshot(Base):
    """Snapshot of the computing environment."""
    __tablename__ = "environment_snapshots"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    python_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    python_executable: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    platform: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    architecture: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    hostname_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    installed_packages: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    safe_environment_metadata: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    hardware: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    gpu: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)


class Metric(Base):
    """A metric recorded during a run."""
    __tablename__ = "metrics"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    numeric_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    text_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    step: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    epoch: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    direction: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # "min" or "max"
    source_type: Mapped[str] = mapped_column(String(30), default=MetricSourceType.MANUAL.value)
    source_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    run: Mapped[Run] = relationship("Run", back_populates="metrics")


class Artifact(Base):
    """An artifact (file, log, image, etc.)."""
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    original_relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    object_store_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    mime_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    artifact_kind: Mapped[str] = mapped_column(String(20), default=ArtifactKind.OTHER.value)
    storage_mode: Mapped[str] = mapped_column(String(20), default=StorageMode.METADATA_ONLY.value)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    # Privacy policy fields
    classification: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    content_risk: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    scan_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    policy_decision: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scanner_version: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    scanned_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    override_used: Mapped[bool] = mapped_column(Boolean, default=False)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Format detection fields
    format_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    detected_format: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    format_detector_version: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Separated policy decisions
    storage_decision: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    export_decision: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Scan timestamp
    scanned_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)


class RunArtifact(Base):
    """Association between runs and artifacts."""
    __tablename__ = "run_artifacts"

    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), primary_key=True)
    artifact_id: Mapped[str] = mapped_column(GUID(), ForeignKey("artifacts.id"), primary_key=True)
    role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    change_type: Mapped[str] = mapped_column(String(20), default=ChangeType.CREATED.value)

    run: Mapped[Run] = relationship("Run", back_populates="run_artifacts")
    artifact: Mapped[Artifact] = relationship("Artifact")


class FileChange(Base):
    """A file change detected during a run."""
    __tablename__ = "file_changes"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    change_type: Mapped[str] = mapped_column(String(20), nullable=False)
    before_fingerprint: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    after_fingerprint: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON

    run: Mapped[Run] = relationship("Run", back_populates="file_changes")


class Note(Base):
    """A mutable research annotation attached to a run."""
    __tablename__ = "notes"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), default=NoteKind.GENERAL.value)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now, onupdate=_utc_now)

    run: Mapped[Optional[Run]] = relationship("Run", back_populates="notes")


class Tag(Base):
    """A tag for grouping runs."""
    __tablename__ = "tags"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    runs: Mapped[list[Run]] = relationship("Run", secondary="run_tags", back_populates="tags")


class RunTag(Base):
    """Association between runs and tags."""
    __tablename__ = "run_tags"

    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), primary_key=True)
    tag_id: Mapped[str] = mapped_column(GUID(), ForeignKey("tags.id"), primary_key=True)


class Report(Base):
    """A generated report."""
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    project_id: Mapped[str] = mapped_column(GUID(), ForeignKey("projects.id"), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    start_date: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    end_date: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
    format: Mapped[str] = mapped_column(String(20), default="markdown")
    content_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    output_artifact_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    project: Mapped[Project] = relationship("Project", back_populates="reports")


class MetricSeries(Base):
    """A named metric series within a run."""
    __tablename__ = "metric_series"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    direction: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    value_type: Mapped[str] = mapped_column(String(20), default="numeric")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    run: Mapped[Run] = relationship("Run")
    points: Mapped[list[MetricPoint]] = relationship("MetricPoint", back_populates="series", cascade="all, delete-orphan")


class MetricPoint(Base):
    """A single measurement point within a metric series."""
    __tablename__ = "metric_points"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    series_id: Mapped[str] = mapped_column(GUID(), ForeignKey("metric_series.id"), nullable=False, index=True)
    step: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    epoch: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sequence: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    numeric_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    text_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    conflict_status: Mapped[str] = mapped_column(String(20), default="none")

    series: Mapped[MetricSeries] = relationship("MetricSeries", back_populates="points")
    evidence: Mapped[list[MetricEvidence]] = relationship("MetricEvidence", back_populates="point", cascade="all, delete-orphan")


class MetricEvidence(Base):
    """An evidence source for a metric point."""
    __tablename__ = "metric_evidence"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    point_id: Mapped[str] = mapped_column(GUID(), ForeignKey("metric_points.id"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extractor_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    extractor_version: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    point: Mapped[MetricPoint] = relationship("MetricPoint", back_populates="evidence")


class RunLog(Base):
    """Formal log lifecycle record for a Run stream."""
    __tablename__ = "run_logs"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    stream: Mapped[str] = mapped_column(String(10), nullable=False)  # stdout, stderr
    state: Mapped[str] = mapped_column(String(20), default="writing")  # writing, finalizing, finalized, failed, recovered

    # Active temp file info
    active_temp_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Finalized object info
    object_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    object_store_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    artifact_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("artifacts.id"), nullable=True)

    # Metadata
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    line_count: Mapped[int] = mapped_column(Integer, default=0)
    encoding: Mapped[str] = mapped_column(String(20), default="utf-8")

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)

    # Status flags
    finalized: Mapped[bool] = mapped_column(Boolean, default=False)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)

    # Recovery
    recovery_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    warning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
