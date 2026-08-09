"""Custom exceptions for ResearchTrace."""

from __future__ import annotations


class ResearchTraceError(Exception):
    """Base exception for ResearchTrace."""

    pass


class ProjectNotFoundError(ResearchTraceError):
    """No ResearchTrace project found."""

    pass


class ProjectAlreadyInitializedError(ResearchTraceError):
    """Project is already initialized."""

    pass


class RunNotFoundError(ResearchTraceError):
    """A requested run could not be found."""

    pass


class InvalidRunIdError(ResearchTraceError):
    """A run identifier is not a UUID or a valid UUID prefix."""

    pass


class AmbiguousRunIdError(ResearchTraceError):
    """A run ID prefix matches multiple runs."""

    def __init__(self, message: str, candidate_count: int = 0) -> None:
        super().__init__(message)
        self.candidate_count = candidate_count


class RunNotFinalizedError(ResearchTraceError):
    """Run is not in a finalized state."""

    pass


class InvalidCommandError(ResearchTraceError):
    """The provided command is invalid."""

    pass


class ConfigurationError(ResearchTraceError):
    """Configuration is invalid."""

    pass


class StorageError(ResearchTraceError):
    """An error in the object store."""

    pass


class ArtifactError(ResearchTraceError):
    """An error handling an artifact."""

    pass


class CaptureError(ResearchTraceError):
    """An error during capture."""

    pass


class RedactionError(ResearchTraceError):
    """An error during secret redaction."""

    pass


class MetricExtractionError(ResearchTraceError):
    """An error extracting metrics."""

    pass


class DatabaseError(ResearchTraceError):
    """A database operation error."""

    pass


class SchemaIncompatibleError(DatabaseError):
    """The on-disk database does not match the declared schema revision."""

    code = "schema_incompatible"

    def __init__(self, issues: list[str]) -> None:
        self.issues = tuple(issues)
        super().__init__(f"{self.code}: " + "; ".join(issues))
