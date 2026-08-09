"""Run execution and management service."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from rich.console import Console

from researchtrace.capture.env_collector import collect_environment_info
from researchtrace.capture.fs_collector import (
    _is_sensitive,
    classify_artifact,
    create_snapshot,
    diff_snapshots,
)
from researchtrace.capture.git_collector import collect_git_info
from researchtrace.capture.process_runner import run_command
from researchtrace.capture.streaming_log import StreamingLogWriter, StreamingLogConfig
from researchtrace.config.settings import load_config
from researchtrace.domain.enums import (
    ArtifactKind,
    ChangeType,
    MetricSourceType,
    RunStatus,
    StorageMode,
)
from researchtrace.domain.models import Artifact, FileChange, Metric, RunArtifact
from researchtrace.metrics.extractors import ExtractedMetric
from researchtrace.metrics.registry import MetricExtractorRegistry
from researchtrace.services.metric_ingestion import MetricIngestionService
from researchtrace.security.artifact_policy import ArtifactPolicy, ArtifactDecision
from researchtrace.security.redactor import LogRedactor
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.object_store import ObjectStore
from researchtrace.storage.repositories import (
    ArtifactRepository,
    EnvironmentSnapshotRepository,
    FileChangeRepository,
    GitSnapshotRepository,
    MetricEvidenceRepo,
    MetricPointRepository,
    MetricRepository,
    MetricSeriesRepository,
    RunRepository,
)

console = Console()


class RunService:
    """Orchestrates experiment run execution."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.config = load_config(project_root)
        self.db_path = project_root / ".researchtrace" / "researchtrace.db"
        self.db = ProjectDatabase(self.db_path)
        self.object_store = ObjectStore(project_root / ".researchtrace" / "objects")
        self.metric_registry = MetricExtractorRegistry()

    def execute_run(
        self,
        command: list[str],
        name: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[list[str]] = None,
        cwd: Optional[Path] = None,
        capture_artifacts: bool = True,
        monitor_resources: bool = True,
        redact_logs: bool = True,
        max_artifact_size: Optional[int] = None,
        replay_of_run_id: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> str:
        """Execute a wrapped experiment run. Returns the run ID."""
        effective_cwd = cwd or self.project_root
        import shlex

        if sys.platform == "win32":
            import subprocess

            display_command = subprocess.list2cmdline(command)
        else:
            display_command = " ".join(shlex.quote(arg) for arg in command)

        redactor = LogRedactor(enabled=redact_logs)
        warnings: list[str] = []

        run_id: Optional[str] = None
        stdout_log: StreamingLogWriter | None = None
        stderr_log: StreamingLogWriter | None = None
        try:
            with get_session(self.db.session_factory) as session:
                # Get or create project
                from researchtrace.storage.repositories import ProjectRepository

                proj_repo = ProjectRepository(session)
                project = proj_repo.get_or_create(self.config.name, str(self.project_root))

                # Create run record
                run_repo = RunRepository(session)
                run = run_repo.create(
                    project_id=project.id,
                    command=command,
                    display_command=display_command,
                    cwd=str(effective_cwd),
                    name=name,
                )
                run.replay_of_run_id = replay_of_run_id
                run_id = run.id
                run.phase = "created"
                run.owner_pid = os.getpid()

                log_config = StreamingLogConfig(
                    project_root=self.project_root,
                    redact=redact_logs,
                )
                stdout_log = StreamingLogWriter("stdout", log_config, run_id=run_id)
                stderr_log = StreamingLogWriter("stderr", log_config, run_id=run_id)
                stdout_log.start()
                stderr_log.start()

                # Create RunLog records for stdout and stderr
                from researchtrace.domain.models import RunLog
                stdout_runlog = RunLog(
                    run_id=run_id,
                    stream="stdout",
                    state="writing",
                    active_temp_path=str(stdout_log.path),
                )
                stderr_runlog = RunLog(
                    run_id=run_id,
                    stream="stderr",
                    state="writing",
                    active_temp_path=str(stderr_log.path),
                )
                session.add(stdout_runlog)
                session.add(stderr_runlog)
                session.flush()

            # Collect pre-run provenance (outside main session for performance)
            console.print("[dim]Collecting pre-run provenance...[/dim]")

            # Git info
            git_info = collect_git_info(self.project_root)

            # Store git diff to object store if available
            diff_artifact_id: Optional[str] = None
            diff_checksum: Optional[str] = None
            diff_object_store_path: Optional[str] = None
            if git_info.tracked_diff:
                redacted_diff = redactor.redact(git_info.tracked_diff)
                diff_checksum = self.object_store.store_bytes(redacted_diff.encode("utf-8"))
                diff_object_path = self.object_store._object_path(diff_checksum)
                diff_object_store_path = str(diff_object_path.relative_to(self.object_store.root))

            # Environment info
            env_info = collect_environment_info()

            # Initialize scanner index for incremental hashing
            from researchtrace.capture.scanner_index import ScannerIndex
            scanner_index_path = self.project_root / ".researchtrace" / "scanner-index.json"
            scanner_index = ScannerIndex(scanner_index_path, project_root=self.project_root)

            # Pre-run filesystem snapshot
            pre_snapshot = create_snapshot(
                self.project_root,
                ignore_patterns=self.config.capture.ignore.patterns,
                follow_symlinks=self.config.capture.follow_symlinks,
                hash_max_bytes=self.config.capture.hash_max_bytes,
                scanner_index=scanner_index,
            )

            # Store git and environment snapshots
            with get_session(self.db.session_factory) as session:
                art_repo = ArtifactRepository(session)
                git_repo = GitSnapshotRepository(session)

                # Create diff artifact if we stored the diff
                if git_info.tracked_diff and diff_checksum is not None:
                    diff_art = art_repo.create(
                        checksum=diff_checksum,
                        original_relative_path="<git-diff>",
                        object_store_path=diff_object_store_path,
                        size_bytes=len(redacted_diff.encode("utf-8")),
                        mime_type="text/x-diff",
                        artifact_kind=ArtifactKind.PATCH.value,
                        storage_mode=StorageMode.COPIED.value,
                    )
                    diff_artifact_id = diff_art.id

                git_snap = git_repo.create(
                    branch=git_info.branch,
                    commit_sha=git_info.commit_sha,
                    commit_subject=git_info.commit_subject,
                    repository_dirty=git_info.repository_dirty,
                    untracked_file_manifest=json.dumps(git_info.untracked_files)
                    if git_info.untracked_files
                    else None,
                    remote_url_redacted=git_info.remote_url_redacted,
                    tracked_diff_artifact_id=diff_artifact_id,
                )

                env_repo = EnvironmentSnapshotRepository(session)
                env_snap = env_repo.create(
                    python_version=env_info.python_version,
                    python_executable=env_info.python_executable,
                    platform=env_info.platform,
                    architecture=env_info.architecture,
                    hostname_hash=env_info.hostname_hash,
                    installed_packages=json.dumps(env_info.installed_packages),
                    safe_environment_metadata=json.dumps(env_info.safe_env_metadata),
                    hardware=json.dumps(env_info.hardware),
                    gpu=json.dumps(env_info.gpu),
                )

                # Update run with snapshots
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                if run:
                    run.git_snapshot_id = git_snap.id
                    run.environment_snapshot_id = env_snap.id
                    run.status = RunStatus.RUNNING.value
                    run.phase = "running"
                    session.flush()

            warnings.extend(git_info.warnings)
            warnings.extend(env_info.warnings)

            # Execute the command
            console.print(f"[bold]Running:[/bold] {display_command}")
            console.print("[dim]" + "-" * 60 + "[/dim]")

            stdout_tail: list[str] = []
            stderr_tail: list[str] = []
            MAX_TAIL = 500  # Keep last 500 lines in memory for CLI feedback

            def on_stdout(line: str) -> None:
                stdout_log.write_line(line)
                stdout_tail.append(line)
                if len(stdout_tail) > MAX_TAIL:
                    stdout_tail.pop(0)
                # Extract metrics from stdout
                extracted = self.metric_registry.extract_from_line(line)
                if extracted:
                    for m in extracted:
                        _extracted_metrics_buffer.append(m)
                print(line)

            def on_stderr(line: str) -> None:
                stderr_log.write_line(line)
                stderr_tail.append(line)
                if len(stderr_tail) > MAX_TAIL:
                    stderr_tail.pop(0)
                print(line, file=sys.stderr)

            _extracted_metrics_buffer: list[ExtractedMetric] = []

            result = run_command(
                command=command,
                cwd=effective_cwd,
                on_stdout=on_stdout,
                on_stderr=on_stderr,
                monitor_resources=self.config.capture.resource_monitor and monitor_resources,
                timeout=timeout,
            )

            console.print("[dim]" + "-" * 60 + "[/dim]")

            # Finalize streaming logs - returns (line_count, size, path, checksum)
            stdout_count, stdout_size, stdout_path, stdout_checksum_log = stdout_log.finalize()
            stderr_count, stderr_size, stderr_path, stderr_checksum_log = stderr_log.finalize()

            # Store each stream independently so one failure never destroys the
            # other stream's recovery evidence.
            stdout_checksum = None
            stderr_checksum = None
            stdout_obj_path = None
            stderr_obj_path = None
            log_storage_errors: dict[str, str] = {}
            for stream, path in (("stdout", stdout_path), ("stderr", stderr_path)):
                try:
                    if path is None or not path.exists():
                        raise OSError("finalized temp file is missing")
                    checksum = self.object_store.store(path)
                    object_path = str(
                        self.object_store._object_path(checksum).relative_to(
                            self.object_store.root
                        )
                    )
                    if stream == "stdout":
                        stdout_checksum = checksum
                        stdout_obj_path = object_path
                    else:
                        stderr_checksum = checksum
                        stderr_obj_path = object_path
                except Exception as exc:
                    message = f"{type(exc).__name__}: {exc}"
                    log_storage_errors[stream] = message
                    warnings.append(f"{stream} log object storage failed: {message}")

            # Persist the recoverable intermediate state before the larger final
            # transaction. Objects and temp files are both still present here.
            with get_session(self.db.session_factory) as session:
                from researchtrace.domain.models import RunLog

                storage_metadata = {
                    "stdout": (
                        stdout_checksum,
                        stdout_obj_path,
                        stdout_size,
                        stdout_count,
                    ),
                    "stderr": (
                        stderr_checksum,
                        stderr_obj_path,
                        stderr_size,
                        stderr_count,
                    ),
                }
                for stream, (checksum, object_path, size, line_count) in storage_metadata.items():
                    run_log = (
                        session.query(RunLog)
                        .filter(RunLog.run_id == run_id, RunLog.stream == stream)
                        .first()
                    )
                    if run_log is None:
                        raise RuntimeError(f"Missing RunLog record for {stream}")
                    run_log.size_bytes = size
                    run_log.line_count = line_count
                    run_log.object_checksum = checksum
                    run_log.object_store_path = object_path
                    run_log.finalized = False
                    if stream in log_storage_errors:
                        run_log.state = "failed"
                        run_log.warning = log_storage_errors[stream]
                        run_log.recovery_status = "temp_retained"
                    else:
                        run_log.state = "finalizing"
                        run_log.warning = None
                        run_log.recovery_status = "object_stored"
                session.flush()

            # Post-run filesystem snapshot
            post_snapshot = create_snapshot(
                self.project_root,
                ignore_patterns=self.config.capture.ignore.patterns,
                follow_symlinks=self.config.capture.follow_symlinks,
                hash_max_bytes=self.config.capture.hash_max_bytes,
                scanner_index=scanner_index,
            )

            fs_diff = diff_snapshots(pre_snapshot, post_snapshot, self.project_root)

            # Update scanner index with post-run state
            for rel_path, fp in post_snapshot.files.items():
                try:
                    scanner_index.update_entry(
                        relative_path=rel_path,
                        size=fp.size,
                        mtime_ns=fp.mtime_ns,
                        file_identity=fp.file_identity or f"unavailable:{rel_path}",
                        fingerprint=fp.checksum,
                        identity_method=fp.identity_method or "unavailable",
                        identity_stability=fp.identity_stability or "low",
                    )
                except OSError:
                    pass

            # Remove entries for deleted files
            for rel_path in fs_diff.deleted:
                scanner_index.remove_entry(rel_path)

            # Save index atomically
            try:
                scanner_index.save()
            except OSError:
                warnings.append("Failed to save scanner index")
            warnings.extend(scanner_index.warnings)

            # Determine status
            if result.interrupted:
                status = RunStatus.INTERRUPTED
            elif result.exit_code == 0:
                status = RunStatus.SUCCEEDED
            else:
                status = RunStatus.FAILED

            # Process artifacts and file changes with privacy policy
            artifact_max = max_artifact_size or self.config.capture.artifact_max_bytes
            artifact_policy = ArtifactPolicy()
            file_changes_data: list[dict] = []
            artifacts_data: list[dict] = []
            run_artifacts_data: list[dict] = []

            for rel_path in fs_diff.created + fs_diff.modified:
                abs_path = self.project_root / rel_path
                if not abs_path.exists() or not abs_path.is_file():
                    continue

                size = abs_path.stat().st_size

                # Apply artifact privacy policy
                privacy_decision = artifact_policy.decide(rel_path, size, abs_path)

                if privacy_decision.decision == ArtifactDecision.BLOCK:
                    warnings.append(f"Blocked sensitive file: {rel_path} ({privacy_decision.reason})")
                    continue

                change_type = (
                    ChangeType.CREATED.value
                    if rel_path in fs_diff.created
                    else ChangeType.MODIFIED.value
                )
                kind = classify_artifact(rel_path)

                storage_mode = StorageMode.METADATA_ONLY.value
                checksum = None
                object_store_path = None

                # Only copy verbatim if policy allows and within size limits
                should_copy = (
                    capture_artifacts
                    and privacy_decision.decision == ArtifactDecision.COPY_VERBATIM
                    and kind != ArtifactKind.OTHER.value
                    and size <= artifact_max
                )

                if should_copy:
                        try:
                            checksum = self.object_store.store(abs_path)
                            object_path = self.object_store._object_path(checksum)
                            object_store_path = str(object_path.relative_to(self.object_store.root))
                            storage_mode = StorageMode.COPIED.value
                        except Exception as e:
                            warnings.append(f"Failed to store artifact {rel_path}: {e}")

                # Build fingerprints from snapshots, not from artifact copy
                before_data = None
                if change_type == ChangeType.MODIFIED.value and rel_path in pre_snapshot.files:
                    bfp = pre_snapshot.files[rel_path]
                    before_data = json.dumps({
                        "size": bfp.size,
                        "checksum": bfp.checksum,
                        "mtime": bfp.mtime,
                    })

                after_data = None
                if rel_path in post_snapshot.files:
                    afp = post_snapshot.files[rel_path]
                    after_data = json.dumps({
                        "size": afp.size,
                        "checksum": afp.checksum,
                        "mtime": afp.mtime,
                    })

                file_changes_data.append(
                    {
                        "relative_path": rel_path,
                        "change_type": change_type,
                        "before_fingerprint": before_data,
                        "after_fingerprint": after_data,
                    }
                )

                if (
                    storage_mode != StorageMode.METADATA_ONLY.value
                    or kind != ArtifactKind.OTHER.value
                ):
                    artifacts_data.append(
                        {
                            "checksum": checksum,
                            "original_relative_path": rel_path,
                            "object_store_path": object_store_path,
                            "size_bytes": size,
                            "artifact_kind": kind,
                            "storage_mode": storage_mode,
                            # Privacy policy fields
                            "classification": privacy_decision.sensitivity.value,
                            "content_risk": privacy_decision.scan_status.value,
                            "scan_status": "scanned" if privacy_decision.scan_status.value != "not_scanned" else "not_scanned",
                            "policy_decision": privacy_decision.decision.value,
                            "decision_reason": privacy_decision.reason,
                            "scanner_version": "0.1.0",
                            "scanned_bytes": size if privacy_decision.scan_status.value != "not_scanned" else None,
                        }
                    )

            for rel_path in fs_diff.deleted:
                before_data = None
                if rel_path in pre_snapshot.files:
                    bfp = pre_snapshot.files[rel_path]
                    before_data = json.dumps({
                        "size": bfp.size,
                        "checksum": bfp.checksum,
                        "mtime": bfp.mtime,
                    })
                file_changes_data.append(
                    {
                        "relative_path": rel_path,
                        "change_type": ChangeType.DELETED.value,
                        "before_fingerprint": before_data,
                    }
                )

            # Store stdout/stderr as artifacts (already stored as objects)
            # Metrics from stderr already extracted via callback during run

            # Extract metrics from changed files (skip sensitive files)
            if capture_artifacts:
                for rel_path in fs_diff.created + fs_diff.modified:
                    if _is_sensitive(rel_path):
                        continue
                    abs_path = self.project_root / rel_path
                    if abs_path.exists() and abs_path.is_file():
                        try:
                            file_metrics = self.metric_registry.extract_from_file(abs_path)
                            _extracted_metrics_buffer.extend(file_metrics)
                        except Exception as e:
                            warnings.append(f"Metric extraction from {rel_path} failed: {e}")

            # Deduplicate metrics: explicit_protocol > structured > inferred_log
            from researchtrace.metrics.dedup import deduplicate_metrics

            deduped_metrics = deduplicate_metrics(_extracted_metrics_buffer)

            # Finalize: store everything in database
            started_at = (
                datetime.fromtimestamp(result.started_at, tz=timezone.utc)
                if result.started_at
                else None
            )
            finished_at = (
                datetime.fromtimestamp(result.finished_at, tz=timezone.utc)
                if result.finished_at
                else None
            )

            with get_session(self.db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                if not run:
                    return run_id

                # Store stdout/stderr artifacts
                art_repo = ArtifactRepository(session)
                stdout_artifact = None
                stderr_artifact = None
                if stdout_checksum:
                    stdout_artifact = art_repo.create(
                        checksum=stdout_checksum,
                        original_relative_path="<stdout>",
                        object_store_path=stdout_obj_path,
                        size_bytes=stdout_size,
                        mime_type="text/plain",
                        artifact_kind=ArtifactKind.LOG.value,
                        storage_mode=StorageMode.COPIED.value,
                    )
                    run.stdout_artifact_id = stdout_artifact.id
                if stderr_checksum:
                    stderr_artifact = art_repo.create(
                        checksum=stderr_checksum,
                        original_relative_path="<stderr>",
                        object_store_path=stderr_obj_path,
                        size_bytes=stderr_size,
                        mime_type="text/plain",
                        artifact_kind=ArtifactKind.LOG.value,
                        storage_mode=StorageMode.COPIED.value,
                    )
                    run.stderr_artifact_id = stderr_artifact.id

                # Update RunLog records with finalized state
                from researchtrace.domain.models import RunLog
                now = datetime.now(timezone.utc)

                stdout_runlog = session.query(RunLog).filter(
                    RunLog.run_id == run_id, RunLog.stream == "stdout"
                ).first()
                if stdout_runlog:
                    stdout_runlog.size_bytes = stdout_size
                    stdout_runlog.line_count = stdout_count
                    stdout_runlog.object_checksum = stdout_checksum
                    stdout_runlog.object_store_path = stdout_obj_path
                    if stdout_artifact and "stdout" not in log_storage_errors:
                        stdout_runlog.state = "finalized"
                        stdout_runlog.finalized = True
                        stdout_runlog.finalized_at = now
                        stdout_runlog.recovery_status = None
                        stdout_runlog.artifact_id = stdout_artifact.id

                stderr_runlog = session.query(RunLog).filter(
                    RunLog.run_id == run_id, RunLog.stream == "stderr"
                ).first()
                if stderr_runlog:
                    stderr_runlog.size_bytes = stderr_size
                    stderr_runlog.line_count = stderr_count
                    stderr_runlog.object_checksum = stderr_checksum
                    stderr_runlog.object_store_path = stderr_obj_path
                    if stderr_artifact and "stderr" not in log_storage_errors:
                        stderr_runlog.state = "finalized"
                        stderr_runlog.finalized = True
                        stderr_runlog.finalized_at = now
                        stderr_runlog.recovery_status = None
                        stderr_runlog.artifact_id = stderr_artifact.id

                # Store file change artifacts
                fc_repo = FileChangeRepository(session)
                for fc_data in file_changes_data:
                    fc_repo.add(run_id=run_id, **fc_data)

                # Store discovered artifacts
                for art_data in artifacts_data:
                    artifact = art_repo.create(**art_data)
                    run_art = RunArtifact(
                        run_id=run_id,
                        artifact_id=artifact.id,
                        role="output",
                        change_type=ChangeType.CREATED.value
                        if art_data.get("original_relative_path") in fs_diff.created
                        else ChangeType.MODIFIED.value,
                    )
                    session.add(run_art)

                # Store metrics (deduplicated)
                metric_repo = MetricRepository(session)
                for extracted in deduped_metrics:
                    metric_repo.add(
                        run_id=run_id,
                        name=extracted.name,
                        numeric_value=extracted.numeric_value,
                        text_value=extracted.text_value,
                        step=extracted.step,
                        epoch=extracted.epoch,
                        unit=extracted.unit,
                        direction=extracted.direction,
                        source_type=extracted.source_type,
                        source_reference=extracted.source_reference,
                        confidence=extracted.confidence,
                    )

                # After legacy metric storage, also write to Evidence Model v2
                ingestion_service = MetricIngestionService(
                    series_repo=MetricSeriesRepository(session),
                    point_repo=MetricPointRepository(session),
                    evidence_repo=MetricEvidenceRepo(session),
                )
                ingestion_result = ingestion_service.ingest(run_id, deduped_metrics)

                # Finalize run
                if monitor_resources and self.config.capture.resource_monitor:
                    result.resource_summary.wall_time_seconds = result.duration_ms / 1000.0
                    resource_summary = json.dumps(result.resource_summary.to_dict())
                else:
                    resource_summary = json.dumps(
                        {
                            "enabled": False,
                            "wall_time_seconds": result.duration_ms / 1000.0,
                        }
                    )

                run_repo.finalize(
                    run=run,
                    status=status,
                    exit_code=result.exit_code,
                    started_at=started_at,
                    finished_at=finished_at,
                    duration_ms=result.duration_ms,
                    resource_summary=resource_summary,
                    capture_warnings=json.dumps(warnings) if warnings else None,
                )
                run.phase = status.value
                session.flush()

            # The Artifact/RunLog/Run transaction has committed. Only now may a
            # successful stream's temp file be removed; failed streams remain.
            cleaned_streams: set[str] = set()
            for stream, path, checksum in (
                ("stdout", stdout_path, stdout_checksum),
                ("stderr", stderr_path, stderr_checksum),
            ):
                if stream in log_storage_errors or checksum is None or path is None:
                    continue
                try:
                    path.unlink(missing_ok=True)
                    cleaned_streams.add(stream)
                except OSError as exc:
                    warnings.append(f"{stream} temp log cleanup failed: {exc}")

            if cleaned_streams:
                with get_session(self.db.session_factory) as session:
                    from researchtrace.domain.models import RunLog

                    (
                        session.query(RunLog)
                        .filter(
                            RunLog.run_id == run_id,
                            RunLog.stream.in_(cleaned_streams),
                            RunLog.state == "finalized",
                        )
                        .update(
                            {RunLog.active_temp_path: None},
                            synchronize_session=False,
                        )
                    )

            # Add notes and tags if provided
            if notes or tags:
                with get_session(self.db.session_factory) as session:
                    from researchtrace.storage.repositories import NoteRepository, TagRepository

                    if notes:
                        note_repo = NoteRepository(session)
                        note_repo.add(run_id=run_id, body=notes)
                    if tags:
                        tag_repo = TagRepository(session)
                        run_repo2 = RunRepository(session)
                        run = run_repo2.get(run_id)
                        if run:
                            for tag_name in tags:
                                tag_repo.add_to_run(run, tag_name)

            # Print summary
            duration_s = result.duration_ms / 1000
            status_color = (
                "green"
                if status == RunStatus.SUCCEEDED
                else "red"
                if status == RunStatus.FAILED
                else "yellow"
            )
            console.print()
            console.print(
                f"[bold]Run {run_id[:8]}[/bold]  [{status_color}]{status.value}[/{status_color}]  {duration_s:.1f}s"
            )
            if git_info.branch:
                console.print(
                    f"  Branch: {git_info.branch} @ {(git_info.commit_sha or 'unknown')[:8]}"
                )
            console.print(f"  Command: {display_command}")

            metric_count = len(deduped_metrics)
            if metric_count:
                console.print(f"  Metrics: {metric_count} extracted")

            file_change_count = len(fs_diff.created) + len(fs_diff.modified) + len(fs_diff.deleted)
            if file_change_count:
                console.print(
                    f"  Files: {len(fs_diff.created)} created, {len(fs_diff.modified)} modified, {len(fs_diff.deleted)} deleted"
                )

            console.print(f"\n  View details: [cyan]rtrace show {run_id[:8]}[/cyan]")

            return run_id
        except Exception as e:
            # Try to finalize the run if we created one
            if run_id:
                try:
                    with get_session(self.db.session_factory) as session:
                        run_repo = RunRepository(session)
                        run = run_repo.get(run_id)
                        if run and run.status in ("created", "running"):
                            run.status = RunStatus.ABANDONED.value
                            run.phase = "abandoned"
                            run.capture_warnings = json.dumps([f"Capture failed: {e}"])
                            session.flush()
                except Exception as e:
                    warnings.append(f"Failed to finalize abandoned run after error: {e}")
            raise
        finally:
            self.db.dispose()
