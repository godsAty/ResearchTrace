"""Enumerations for ResearchTrace domain models."""
from enum import Enum


class RunStatus(str, Enum):
    """Status of a research run."""
    CREATED = "created"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    ABANDONED = "abandoned"


class ArtifactKind(str, Enum):
    """Classification of artifacts."""
    IMAGE = "image"
    TABLE = "table"
    JSON = "json"
    MODEL = "model"
    LOG = "log"
    REPORT = "report"
    PATCH = "patch"
    TEXT = "text"
    ARCHIVE = "archive"
    OTHER = "other"


class StorageMode(str, Enum):
    """How an artifact is stored."""
    COPIED = "copied"
    REFERENCED = "referenced"
    METADATA_ONLY = "metadata_only"


class ChangeType(str, Enum):
    """Type of file change detected."""
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    UNCHANGED_REFERENCE = "unchanged_reference"


class MetricSourceType(str, Enum):
    """Source of a metric value."""
    EXPLICIT_PROTOCOL = "explicit_protocol"
    STRUCTURED_JSON = "structured_json"
    STRUCTURED_CSV = "structured_csv"
    INFERRED_LOG = "inferred_log"
    MANUAL = "manual"


class NoteKind(str, Enum):
    """Kind of research note."""
    OBSERVATION = "observation"
    CONCLUSION = "conclusion"
    FAILURE_REASON = "failure_reason"
    NEXT_STEP = "next_step"
    GENERAL = "general"
