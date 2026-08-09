"""Repository classes for database access."""

from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import desc
from sqlalchemy.orm import Session

from researchtrace.domain.enums import NoteKind, RunStatus
from researchtrace.domain.models import (
    Artifact,
    EnvironmentSnapshot,
    FileChange,
    GitSnapshot,
    Metric,
    MetricEvidence,
    MetricPoint,
    MetricSeries,
    Note,
    Project,
    Report,
    Run,
    RunArtifact,
    RunTag,
    Tag,
)
from researchtrace.domain.models import generate_id
from researchtrace.exceptions import AmbiguousRunIdError


class ProjectRepository:
    """Repository for Project entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_or_create(self, name: str, root_path: str) -> Project:
        """Get existing project or create a new one."""
        project = self._session.query(Project).first()
        if project is None:
            project = Project(name=name, root_path=root_path)
            self._session.add(project)
            self._session.flush()
        return project

    def get(self) -> Optional[Project]:
        """Get the single project."""
        return self._session.query(Project).first()

    def update(self, project: Project, **kwargs: object) -> None:
        """Update project fields."""
        for key, value in kwargs.items():
            if hasattr(project, key):
                setattr(project, key, value)
        self._session.flush()


class RunRepository:
    """Repository for Run entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        project_id: str,
        command: list[str],
        display_command: str,
        cwd: str,
        name: Optional[str] = None,
    ) -> Run:
        """Create a new run record."""
        import json

        run = Run(
            id=generate_id(),
            project_id=project_id,
            name=name,
            status=RunStatus.CREATED.value,
            command_json=json.dumps(command),
            display_command=display_command,
            cwd=cwd,
        )
        self._session.add(run)
        self._session.flush()
        return run

    def get(self, run_id: str) -> Optional[Run]:
        """Get a run by ID."""
        return self._session.query(Run).filter(Run.id == run_id).first()

    def get_by_prefix(self, prefix: str) -> Optional[Run]:
        """Get a run by ID prefix."""
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        results = self._session.query(Run).filter(Run.id.like(f"{escaped}%", escape="\\")).all()
        if len(results) == 1:
            return results[0]
        if len(results) > 1:
            raise AmbiguousRunIdError(
                "Run ID prefix matches multiple runs.",
                candidate_count=len(results),
            )
        return None

    def list_runs(
        self,
        project_id: str,
        limit: int = 50,
        status: Optional[str] = None,
        tag: Optional[str] = None,
        offset: int = 0,
    ) -> Sequence[Run]:
        """List runs with optional filtering."""
        query = self._session.query(Run).filter(Run.project_id == project_id)
        if status:
            query = query.filter(Run.status == status)
        if tag:
            query = query.join(Run.tags).filter(Tag.normalized_name == tag.lower())
        query = query.order_by(desc(Run.created_at))
        query = query.offset(offset).limit(limit)
        return query.all()

    def count(self, project_id: str, status: Optional[str] = None, tag: Optional[str] = None) -> int:
        """Count runs with optional filtering."""
        query = self._session.query(Run).filter(Run.project_id == project_id)
        if status:
            query = query.filter(Run.status == status)
        if tag:
            query = query.join(Run.tags).filter(Tag.normalized_name == tag.lower())
        return query.count()

    def update_status(self, run: Run, status: RunStatus) -> None:
        """Update run status."""
        run.status = status.value
        self._session.flush()

    def finalize(
        self,
        run: Run,
        status: RunStatus,
        exit_code: Optional[int],
        started_at: object,
        finished_at: object,
        duration_ms: int,
        resource_summary: Optional[str] = None,
        capture_warnings: Optional[str] = None,
    ) -> None:
        """Finalize a run with all results."""
        run.status = status.value
        run.exit_code = exit_code
        run.started_at = started_at
        run.finished_at = finished_at
        run.duration_ms = duration_ms
        run.resource_summary = resource_summary
        run.capture_warnings = capture_warnings
        self._session.flush()


class GitSnapshotRepository:
    """Repository for GitSnapshot entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, **kwargs: object) -> GitSnapshot:
        """Create a new Git snapshot."""
        snapshot = GitSnapshot(**kwargs)  # type: ignore[arg-type]
        self._session.add(snapshot)
        self._session.flush()
        return snapshot


class EnvironmentSnapshotRepository:
    """Repository for EnvironmentSnapshot entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, **kwargs: object) -> EnvironmentSnapshot:
        """Create a new environment snapshot."""
        snapshot = EnvironmentSnapshot(**kwargs)  # type: ignore[arg-type]
        self._session.add(snapshot)
        self._session.flush()
        return snapshot


class MetricRepository:
    """Repository for Metric entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, run_id: str, **kwargs: object) -> Metric:
        """Add a metric to a run."""
        metric = Metric(run_id=run_id, **kwargs)  # type: ignore[arg-type]
        self._session.add(metric)
        self._session.flush()
        return metric

    def get_for_run(self, run_id: str) -> Sequence[Metric]:
        """Get all metrics for a run."""
        return self._session.query(Metric).filter(Metric.run_id == run_id).all()

    def add_many(self, metrics: list[Metric]) -> None:
        """Add multiple metrics."""
        self._session.add_all(metrics)
        self._session.flush()


class ArtifactRepository:
    """Repository for Artifact entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, **kwargs: object) -> Artifact:
        """Create a new artifact."""
        artifact = Artifact(**kwargs)  # type: ignore[arg-type]
        self._session.add(artifact)
        self._session.flush()
        return artifact

    def get(self, artifact_id: str) -> Optional[Artifact]:
        """Get an artifact by ID."""
        return self._session.query(Artifact).filter(Artifact.id == artifact_id).first()

    def get_for_run(self, run_id: str) -> Sequence[tuple[RunArtifact, Artifact]]:
        """Get all artifacts associated with a run."""
        return (
            self._session.query(RunArtifact, Artifact)
            .join(Artifact, RunArtifact.artifact_id == Artifact.id)
            .filter(RunArtifact.run_id == run_id)
            .all()
        )


class FileChangeRepository:
    """Repository for FileChange entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, run_id: str, **kwargs: object) -> FileChange:
        """Add a file change record."""
        fc = FileChange(run_id=run_id, **kwargs)  # type: ignore[arg-type]
        self._session.add(fc)
        self._session.flush()
        return fc

    def get_for_run(self, run_id: str) -> Sequence[FileChange]:
        """Get all file changes for a run."""
        return self._session.query(FileChange).filter(FileChange.run_id == run_id).all()


class NoteRepository:
    """Repository for Note entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, run_id: str, body: str, kind: str = NoteKind.GENERAL.value) -> Note:
        """Add a note to a run."""
        note = Note(run_id=run_id, body=body, kind=kind)
        self._session.add(note)
        self._session.flush()
        return note

    def get(self, note_id: str) -> Optional[Note]:
        """Get a note by ID."""
        return self._session.query(Note).filter(Note.id == note_id).first()

    def update(self, note: Note, body: str) -> None:
        """Update note body."""
        note.body = body
        self._session.flush()

    def delete(self, note: Note) -> None:
        """Delete a note."""
        self._session.delete(note)
        self._session.flush()

    def get_for_run(self, run_id: str) -> Sequence[Note]:
        """Get all notes for a run."""
        return self._session.query(Note).filter(Note.run_id == run_id).all()


class TagRepository:
    """Repository for Tag entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_or_create(self, name: str) -> Tag:
        """Get an existing tag or create a new one."""
        normalized = name.lower().strip()
        tag = self._session.query(Tag).filter(Tag.normalized_name == normalized).first()
        if tag is None:
            tag = Tag(name=name.strip(), normalized_name=normalized)
            self._session.add(tag)
            self._session.flush()
        return tag

    def add_to_run(self, run: Run, tag_name: str) -> Tag:
        """Add a tag to a run."""
        tag = self.get_or_create(tag_name)
        if tag not in run.tags:
            run.tags.append(tag)
            self._session.flush()
        return tag

    def remove_from_run(self, run: Run, tag_name: str) -> bool:
        """Remove a tag from a run. Returns True if found and removed."""
        normalized = tag_name.lower().strip()
        for tag in run.tags:
            if tag.normalized_name == normalized:
                run.tags.remove(tag)
                self._session.flush()
                return True
        return False

    def get_for_run(self, run: Run) -> list[Tag]:
        """Get all tags for a run."""
        return list(run.tags)


class ReportRepository:
    """Repository for Report entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, project_id: str, **kwargs: object) -> Report:
        """Create a new report record."""
        report = Report(project_id=project_id, **kwargs)  # type: ignore[arg-type]
        self._session.add(report)
        self._session.flush()
        return report


class MetricSeriesRepository:
    """Repository for MetricSeries entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, run_id: str, name: str, **kwargs: object) -> MetricSeries:
        series = MetricSeries(run_id=run_id, name=name, **kwargs)  # type: ignore[arg-type]
        self._session.add(series)
        self._session.flush()
        return series

    def get_for_run(self, run_id: str) -> Sequence[MetricSeries]:
        return self._session.query(MetricSeries).filter(MetricSeries.run_id == run_id).all()

    def get_by_name(self, run_id: str, name: str) -> Optional[MetricSeries]:
        return self._session.query(MetricSeries).filter(
            MetricSeries.run_id == run_id, MetricSeries.name == name
        ).first()

    def get_by_identity(
        self,
        run_id: str,
        name: str,
        unit: Optional[str],
        direction: Optional[str],
        value_type: str,
    ) -> Optional[MetricSeries]:
        """Get series by full identity."""
        query = self._session.query(MetricSeries).filter(
            MetricSeries.run_id == run_id,
            MetricSeries.name == name,
            MetricSeries.value_type == value_type,
        )
        if unit is not None:
            query = query.filter(MetricSeries.unit == unit)
        else:
            query = query.filter(MetricSeries.unit.is_(None))
        if direction is not None:
            query = query.filter(MetricSeries.direction == direction)
        else:
            query = query.filter(MetricSeries.direction.is_(None))
        return query.first()


class MetricPointRepository:
    """Repository for MetricPoint entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, series_id: str, **kwargs: object) -> MetricPoint:
        point = MetricPoint(series_id=series_id, **kwargs)  # type: ignore[arg-type]
        self._session.add(point)
        self._session.flush()
        return point

    def get_for_series_at_position(self, series_id: str, step: Optional[int], epoch: Optional[int]) -> list:
        """Get all points in a series at a given step/epoch."""
        from researchtrace.domain.models import MetricPoint

        query = self._session.query(MetricPoint).filter(MetricPoint.series_id == series_id)
        if step is not None:
            query = query.filter(MetricPoint.step == step)
        else:
            query = query.filter(MetricPoint.step.is_(None))
        if epoch is not None:
            query = query.filter(MetricPoint.epoch == epoch)
        else:
            query = query.filter(MetricPoint.epoch.is_(None))
        return query.all()

    def get_max_sequence(self, series_id: str) -> Optional[int]:
        """Get the maximum sequence number in a series."""
        from researchtrace.domain.models import MetricPoint
        from sqlalchemy import func

        result = self._session.query(func.max(MetricPoint.sequence)).filter(
            MetricPoint.series_id == series_id
        ).scalar()
        return result

    def get_for_series(self, series_id: str) -> list:
        """Get all points in a series, ordered by step/epoch/sequence."""
        from researchtrace.domain.models import MetricPoint

        return (
            self._session.query(MetricPoint)
            .filter(MetricPoint.series_id == series_id)
            .order_by(
                MetricPoint.step.asc().nullslast(),
                MetricPoint.epoch.asc().nullslast(),
                MetricPoint.sequence.asc().nullslast(),
            )
            .all()
        )


class MetricEvidenceRepo:
    """Repository for MetricEvidence entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, point_id: str, **kwargs: object) -> MetricEvidence:
        evidence = MetricEvidence(point_id=point_id, **kwargs)  # type: ignore[arg-type]
        self._session.add(evidence)
        self._session.flush()
        return evidence

    def get_for_point(self, point_id: str) -> list:
        """Get all evidence for a point."""
        from researchtrace.domain.models import MetricEvidence

        return self._session.query(MetricEvidence).filter(
            MetricEvidence.point_id == point_id
        ).all()
