"""Tests for domain model enums and exception hierarchy."""
import pytest

from researchtrace.domain.enums import (
    RunStatus,
    ArtifactKind,
    MetricSourceType,
    NoteKind,
    StorageMode,
    ChangeType,
)
from researchtrace.exceptions import (
    ResearchTraceError,
    ProjectNotFoundError,
    ProjectAlreadyInitializedError,
    RunNotFoundError,
    AmbiguousRunIdError,
    RunNotFinalizedError,
    InvalidCommandError,
    ConfigurationError,
    StorageError,
    ArtifactError,
    CaptureError,
    RedactionError,
    MetricExtractionError,
    DatabaseError,
)


class TestRunStatus:
    def test_status_values(self):
        assert RunStatus.CREATED.value == "created"
        assert RunStatus.RUNNING.value == "running"
        assert RunStatus.SUCCEEDED.value == "succeeded"
        assert RunStatus.FAILED.value == "failed"
        assert RunStatus.INTERRUPTED.value == "interrupted"
        assert RunStatus.ABANDONED.value == "abandoned"

    def test_status_count(self):
        assert len(RunStatus) == 6

    def test_is_string_enum(self):
        assert isinstance(RunStatus.CREATED, str)
        assert RunStatus.CREATED == "created"


class TestArtifactKind:
    def test_artifact_kinds(self):
        assert ArtifactKind.IMAGE.value == "image"
        assert ArtifactKind.TABLE.value == "table"
        assert ArtifactKind.JSON.value == "json"
        assert ArtifactKind.MODEL.value == "model"
        assert ArtifactKind.LOG.value == "log"
        assert ArtifactKind.REPORT.value == "report"
        assert ArtifactKind.PATCH.value == "patch"
        assert ArtifactKind.TEXT.value == "text"
        assert ArtifactKind.ARCHIVE.value == "archive"
        assert ArtifactKind.OTHER.value == "other"

    def test_artifact_count(self):
        assert len(ArtifactKind) == 10


class TestMetricSourceType:
    def test_metric_source_types(self):
        assert MetricSourceType.EXPLICIT_PROTOCOL.value == "explicit_protocol"
        assert MetricSourceType.STRUCTURED_JSON.value == "structured_json"
        assert MetricSourceType.STRUCTURED_CSV.value == "structured_csv"
        assert MetricSourceType.INFERRED_LOG.value == "inferred_log"
        assert MetricSourceType.MANUAL.value == "manual"

    def test_metric_source_count(self):
        assert len(MetricSourceType) == 5


class TestNoteKind:
    def test_note_kinds(self):
        assert NoteKind.OBSERVATION.value == "observation"
        assert NoteKind.CONCLUSION.value == "conclusion"
        assert NoteKind.FAILURE_REASON.value == "failure_reason"
        assert NoteKind.NEXT_STEP.value == "next_step"
        assert NoteKind.GENERAL.value == "general"

    def test_note_kind_count(self):
        assert len(NoteKind) == 5


class TestStorageMode:
    def test_storage_modes(self):
        assert StorageMode.COPIED.value == "copied"
        assert StorageMode.REFERENCED.value == "referenced"
        assert StorageMode.METADATA_ONLY.value == "metadata_only"

    def test_storage_mode_count(self):
        assert len(StorageMode) == 3


class TestChangeType:
    def test_change_types(self):
        assert ChangeType.CREATED.value == "created"
        assert ChangeType.MODIFIED.value == "modified"
        assert ChangeType.DELETED.value == "deleted"
        assert ChangeType.UNCHANGED_REFERENCE.value == "unchanged_reference"

    def test_change_type_count(self):
        assert len(ChangeType) == 4


class TestExceptionHierarchy:
    def test_all_exceptions_inherit_base(self):
        """All custom exceptions should inherit from ResearchTraceError."""
        exception_classes = [
            ProjectNotFoundError,
            ProjectAlreadyInitializedError,
            RunNotFoundError,
            AmbiguousRunIdError,
            RunNotFinalizedError,
            InvalidCommandError,
            ConfigurationError,
            StorageError,
            ArtifactError,
            CaptureError,
            RedactionError,
            MetricExtractionError,
            DatabaseError,
        ]
        for exc_cls in exception_classes:
            assert issubclass(exc_cls, ResearchTraceError)
            assert issubclass(exc_cls, Exception)

    def test_exceptions_can_be_raised(self):
        """All custom exceptions should be instantiable and raisable."""
        exception_classes = [
            ProjectNotFoundError,
            ProjectAlreadyInitializedError,
            RunNotFoundError,
            AmbiguousRunIdError,
            RunNotFinalizedError,
            InvalidCommandError,
            ConfigurationError,
            StorageError,
            ArtifactError,
            CaptureError,
            RedactionError,
            MetricExtractionError,
            DatabaseError,
        ]
        for exc_cls in exception_classes:
            with pytest.raises(ResearchTraceError):
                raise exc_cls("test message")

    def test_exception_with_message(self):
        exc = StorageError("disk full")
        assert str(exc) == "disk full"

    def test_catch_specific_as_base(self):
        """Specific exceptions should be catchable via the base class."""
        with pytest.raises(ResearchTraceError):
            raise ConfigurationError("bad config")

    def test_exception_count(self):
        """Verify the expected number of custom exception classes."""
        exception_classes = [
            ProjectNotFoundError,
            ProjectAlreadyInitializedError,
            RunNotFoundError,
            AmbiguousRunIdError,
            RunNotFinalizedError,
            InvalidCommandError,
            ConfigurationError,
            StorageError,
            ArtifactError,
            CaptureError,
            RedactionError,
            MetricExtractionError,
            DatabaseError,
        ]
        assert len(exception_classes) == 13


class TestNewExceptions:
    def test_ambiguous_run_id_error(self):
        from researchtrace.exceptions import AmbiguousRunIdError, ResearchTraceError
        assert issubclass(AmbiguousRunIdError, ResearchTraceError)
        with pytest.raises(AmbiguousRunIdError):
            raise AmbiguousRunIdError("ambiguous prefix")

    def test_run_not_found_error(self):
        from researchtrace.exceptions import RunNotFoundError, ResearchTraceError
        assert issubclass(RunNotFoundError, ResearchTraceError)
