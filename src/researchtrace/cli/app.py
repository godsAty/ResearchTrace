"""Main CLI application for ResearchTrace."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, Optional

import typer
from rich.console import Console
from rich.table import Table

from researchtrace import __version__

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from researchtrace.domain.models import Run

app = typer.Typer(
    name="rtrace",
    help="ResearchTrace — The local-first black box for computational research.",
    add_completion=False,
)
console = Console()
error_console = Console(stderr=True)


def fail(message: str, exit_code: int = 1) -> NoReturn:
    """Write an error to stderr and exit."""
    error_console.print(f"[red]Error:[/red] {message}")
    raise typer.Exit(exit_code)


def _emit_json(data: object) -> None:
    """Output a single valid JSON document to stdout without Rich formatting."""
    sys.stdout.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")


def _emit_error(message: str) -> None:
    """Write a structured error to stderr (for JSON mode)."""
    error_console.print(f"Error: {message}")


privacy_app = typer.Typer(help="Privacy and artifact scanning commands.")
storage_app = typer.Typer(help="Storage management commands.")
# Subcommand groups
note_app = typer.Typer(help="Manage research notes on runs.")
tag_app = typer.Typer(help="Manage run tags.")
report_app = typer.Typer(help="Generate reports.")
groups_app = typer.Typer(help="Experiment group management.")
decisions_app = typer.Typer(help="Research decision management.")
app.add_typer(note_app, name="note")
app.add_typer(tag_app, name="tag")
app.add_typer(report_app, name="report")
app.add_typer(privacy_app, name="privacy")
app.add_typer(storage_app, name="storage")
app.add_typer(groups_app, name="group")
app.add_typer(decisions_app, name="decision")


def _get_project_root() -> Path:
    """Find project root or exit with error."""
    from researchtrace.config.settings import find_project_root

    root = find_project_root()
    if root is None:
        fail("No ResearchTrace project found. Run 'rtrace init' to initialize a project.")
    from researchtrace.storage.database import validate_schema_fully

    db_path = root / ".researchtrace" / "researchtrace.db"
    valid, issues = validate_schema_fully(db_path)
    if not valid:
        fail("schema_incompatible: " + "; ".join(issues))
    return root


def _resolve_run(session: Session, run_id_str: str) -> Run:
    """Resolve run ID with CLI-appropriate error handling."""
    from researchtrace.exceptions import (
        AmbiguousRunIdError,
        InvalidRunIdError,
        RunNotFoundError,
    )
    from researchtrace.services.run_resolver import resolve_run_id

    try:
        return resolve_run_id(session, run_id_str)
    except AmbiguousRunIdError as e:
        fail(str(e), exit_code=2)
    except InvalidRunIdError as e:
        fail(str(e), exit_code=2)
    except RunNotFoundError as e:
        fail(str(e), exit_code=1)


@app.command()
def version() -> None:
    """Show ResearchTrace version."""
    console.print(f"ResearchTrace v{__version__}")


@app.command()
def init(
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Project name"),
    path: Optional[Path] = typer.Argument(None, help="Project root path"),
) -> None:
    """Initialize a ResearchTrace project in the current or specified directory."""
    from researchtrace.exceptions import SchemaIncompatibleError
    from researchtrace.services.project_service import ProjectService

    svc = ProjectService()
    try:
        svc.init_project(root=path, name=name)
    except SchemaIncompatibleError as exc:
        fail(str(exc))


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def run(
    ctx: typer.Context,
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Run name"),
    note: Optional[str] = typer.Option(None, "--note", help="Run note"),
    tag: Optional[list[str]] = typer.Option(None, "--tag", "-t", help="Run tags"),
    cwd: Optional[Path] = typer.Option(None, "--cwd", help="Working directory"),
    no_artifacts: bool = typer.Option(False, "--no-artifacts", help="Skip artifact capture"),
    no_resource_monitor: bool = typer.Option(
        False, "--no-resource-monitor", help="Skip resource monitoring"
    ),
    no_redact: bool = typer.Option(False, "--no-redact", help="Disable log redaction"),
    max_artifact_size: Optional[str] = typer.Option(
        None, "--max-artifact-size", help="Max artifact size (e.g., 25MB)"
    ),
    timeout: Optional[float] = typer.Option(
        None,
        "--timeout",
        min=0.001,
        help="Terminate the complete process tree after this many seconds.",
    ),
) -> None:
    """Run an experiment command with provenance capture.

    Usage: rtrace run [OPTIONS] -- <COMMAND> [ARGUMENTS...]
    """
    if not ctx.args:
        fail("No command provided. Usage: rtrace run [OPTIONS] -- <COMMAND> [ARGUMENTS...]")

    project_root = _get_project_root()
    command = ctx.args

    # Parse max artifact size
    max_bytes = None
    if max_artifact_size:
        max_bytes = _parse_size(max_artifact_size)

    from researchtrace.services.run_service import RunService

    svc = RunService(project_root)
    run_id = svc.execute_run(
        command=command,
        name=name,
        notes=note,
        tags=tag,
        cwd=cwd,
        capture_artifacts=not no_artifacts,
        monitor_resources=not no_resource_monitor,
        redact_logs=not no_redact,
        max_artifact_size=max_bytes,
        timeout=timeout,
    )

    # Propagate exit code
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import RunRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            repo = RunRepository(session)
            run_obj = repo.get(run_id)
            if run_obj and run_obj.exit_code is not None and run_obj.exit_code != 0:
                raise typer.Exit(run_obj.exit_code)


@app.command("list")
def list_runs(
    limit: int = typer.Option(20, "--limit", "-l", help="Max runs to show"),
    status: Optional[str] = typer.Option(None, "--status", "-s", help="Filter by status"),
    tag: Optional[str] = typer.Option(None, "--tag", "-t", help="Filter by tag"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """List experiment runs."""
    project_root = _get_project_root()
    from researchtrace.config.settings import load_config
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import ProjectRepository, RunRepository

    config = load_config(project_root)
    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                console.print("[yellow]No runs found. Project not initialized.[/yellow]")
                return

            run_repo = RunRepository(session)
            runs = run_repo.list_runs(
                project_id=project.id,
                limit=limit,
                status=status,
                tag=tag,
            )

            if json_output:
                data = []
                for r in runs:
                    data.append(
                        {
                            "id": r.id,
                            "name": r.name,
                            "status": r.status,
                            "command": r.display_command,
                            "started_at": r.started_at.isoformat() if r.started_at else None,
                            "duration_ms": r.duration_ms,
                            "exit_code": r.exit_code,
                            "tags": [t.name for t in r.tags],
                        }
                    )
                _emit_json(data)
                return

            if not runs:
                console.print("[dim]No runs found.[/dim]")
                return

            table = Table(title="Runs", show_lines=False)
            table.add_column("ID", style="cyan", max_width=12)
            table.add_column("Name", max_width=20)
            table.add_column("Status", max_width=12)
            table.add_column("Started", max_width=20)
            table.add_column("Duration", max_width=10, justify="right")
            table.add_column("Command", max_width=40)
            table.add_column("Tags", max_width=20)

            for r in runs:
                status_style = {
                    "succeeded": "green",
                    "failed": "red",
                    "running": "yellow",
                    "interrupted": "yellow",
                    "abandoned": "dim",
                }.get(r.status, "white")

                duration = f"{r.duration_ms / 1000:.1f}s" if r.duration_ms else "-"
                started = r.started_at.strftime("%Y-%m-%d %H:%M") if r.started_at else "-"
                tags_str = ", ".join(t.name for t in r.tags) if r.tags else ""

                table.add_row(
                    r.id[:8],
                    r.name or "-",
                    f"[{status_style}]{r.status}[/{status_style}]",
                    started,
                    duration,
                    (r.display_command or "-")[:40],
                    tags_str,
                )

            console.print(table)


@app.command()
def show(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Show detailed information about a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import (
        MetricRepository,
        MetricSeriesRepository,
        ArtifactRepository,
        FileChangeRepository,
        NoteRepository,
    )

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            if json_output:
                import json as _json

                # Git info
                git_info = None
                if run.git_snapshot:
                    gs = run.git_snapshot
                    git_info = {
                        "branch": gs.branch,
                        "commit_sha": gs.commit_sha,
                        "commit_subject": gs.commit_subject,
                        "repository_dirty": gs.repository_dirty,
                    }

                # Environment info
                env_info = None
                if run.environment_snapshot:
                    es = run.environment_snapshot
                    env_info = {
                        "python_version": es.python_version,
                        "platform": es.platform,
                        "architecture": es.architecture,
                    }

                # Resource summary
                resource_summary = None
                if run.resource_summary:
                    try:
                        resource_summary = _json.loads(run.resource_summary)
                    except (_json.JSONDecodeError, TypeError):
                        pass

                # Capture warnings
                capture_warnings = None
                if run.capture_warnings:
                    try:
                        capture_warnings = _json.loads(run.capture_warnings)
                    except (_json.JSONDecodeError, TypeError):
                        pass

                # Metrics
                metric_repo = MetricRepository(session)
                metrics_data = [
                    {
                        "name": m.name,
                        "value": m.numeric_value,
                        "step": m.step,
                        "source_type": m.source_type,
                        "confidence": m.confidence,
                    }
                    for m in metric_repo.get_for_run(run.id)
                ]

                # Artifacts
                art_repo = ArtifactRepository(session)
                artifacts_data = [
                    {
                        "path": art.original_relative_path,
                        "kind": art.artifact_kind,
                        "size_bytes": art.size_bytes,
                        "storage_mode": art.storage_mode,
                    }
                    for ra, art in art_repo.get_for_run(run.id)
                ]

                # File changes
                fc_repo = FileChangeRepository(session)
                changes_data = [
                    {
                        "path": fc.relative_path,
                        "change_type": fc.change_type,
                    }
                    for fc in fc_repo.get_for_run(run.id)
                ]

                # Notes
                note_repo = NoteRepository(session)
                notes_data = [
                    {
                        "id": n.id,
                        "kind": n.kind,
                        "body": n.body,
                        "created_at": n.created_at.isoformat() if n.created_at else None,
                    }
                    for n in note_repo.get_for_run(run.id)
                ]

                # Metric Series (Evidence Model)
                series_repo_obj = MetricSeriesRepository(session)
                series_list = series_repo_obj.get_for_run(run.id)
                metric_series = []
                for s in series_list:
                    points = []
                    for p in s.points:
                        evidence = [{"source_type": e.source_type, "confidence": e.confidence} for e in p.evidence]
                        points.append({
                            "step": p.step, "epoch": p.epoch,
                            "numeric_value": p.numeric_value, "text_value": p.text_value,
                            "conflict_status": p.conflict_status, "evidence": evidence,
                        })
                    metric_series.append({
                        "name": s.name, "unit": s.unit, "direction": s.direction,
                        "value_type": s.value_type, "points": points,
                    })

                # Final metric selections
                from researchtrace.services.metric_selection import select_final_point

                final_selections = []
                for s in series_list:
                    point_dicts = [
                        {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                         "numeric_value": p.numeric_value, "text_value": p.text_value,
                         "conflict_status": p.conflict_status}
                        for p in s.points
                    ]
                    selection = select_final_point(point_dicts, name=s.name)
                    final_selections.append({
                        "name": selection.name,
                        "final_status": "ambiguous" if selection.has_conflicts else "resolved",
                        "final_value": selection.final_value,
                        "final_step": selection.final_step,
                        "selection_reason": selection.selection_reason,
                    })

                data = {
                    "id": run.id,
                    "name": run.name,
                    "status": run.status,
                    "command": run.display_command,
                    "cwd": run.cwd,
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                    "duration_ms": run.duration_ms,
                    "exit_code": run.exit_code,
                    "git": git_info,
                    "environment": env_info,
                    "resource_summary": resource_summary,
                    "capture_warnings": capture_warnings,
                    "metrics": metrics_data,
                    "metric_series": metric_series,
                    "final_selections": final_selections,
                    "artifacts": artifacts_data,
                    "file_changes": changes_data,
                    "notes": notes_data,
                    "tags": [t.name for t in run.tags],
                }
                _emit_json(data)
                return

            # Rich output
            status_color = (
                "green"
                if run.status == "succeeded"
                else "red"
                if run.status == "failed"
                else "yellow"
            )

            console.print(
                f"\n[bold]Run {run.id[:8]}[/bold]  [{status_color}]{run.status}[/{status_color}]"
            )
            if run.name:
                console.print(f"  Name: {run.name}")
            console.print(f"  Command: {run.display_command}")
            console.print(f"  Working dir: {run.cwd}")
            console.print(f"  Exit code: {run.exit_code if run.exit_code is not None else '-'}")

            if run.started_at:
                console.print(f"  Started: {run.started_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            if run.finished_at:
                console.print(f"  Finished: {run.finished_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            if run.duration_ms:
                console.print(f"  Duration: {run.duration_ms / 1000:.1f}s")

            # Git info
            if run.git_snapshot:
                gs = run.git_snapshot
                console.print(f"\n[bold]Git[/bold]")
                console.print(f"  Branch: {gs.branch or '-'}")
                console.print(f"  Commit: {(gs.commit_sha or '-')[:12]}")
                console.print(f"  Subject: {gs.commit_subject or '-'}")
                console.print(f"  Dirty: {'Yes' if gs.repository_dirty else 'No'}")

            # Environment
            if run.environment_snapshot:
                es = run.environment_snapshot
                console.print(f"\n[bold]Environment[/bold]")
                console.print(f"  Python: {es.python_version or '-'}")
                console.print(f"  Platform: {es.platform or '-'}")

            # Metrics
            metric_repo = MetricRepository(session)
            metrics = metric_repo.get_for_run(run.id)
            if metrics:
                console.print(f"\n[bold]Metrics[/bold]")
                for m in metrics:
                    val = m.numeric_value if m.numeric_value is not None else m.text_value
                    source_label = f"[dim]({m.source_type})[/dim]"
                    console.print(f"  {m.name}: {val} {source_label}")

            # Artifacts
            art_repo = ArtifactRepository(session)
            artifacts = art_repo.get_for_run(run.id)
            if artifacts:
                console.print(f"\n[bold]Artifacts[/bold]")
                for ra, art in artifacts:
                    size_kb = art.size_bytes / 1024
                    console.print(
                        f"  {art.original_relative_path} ({size_kb:.1f} KB, {art.artifact_kind})"
                    )

            # File changes
            fc_repo = FileChangeRepository(session)
            changes = fc_repo.get_for_run(run.id)
            if changes:
                console.print(f"\n[bold]File Changes[/bold]")
                for fc in changes:
                    icon = {"created": "+", "modified": "~", "deleted": "-"}.get(
                        fc.change_type, "?"
                    )
                    console.print(f"  {icon} {fc.relative_path}")

            # Notes
            note_repo = NoteRepository(session)
            notes = note_repo.get_for_run(run.id)
            if notes:
                console.print(f"\n[bold]Notes[/bold]")
                for n in notes:
                    console.print(f"  [{n.kind}] {n.body}")

            # Tags
            if run.tags:
                console.print(f"\n[bold]Tags[/bold]")
                console.print(f"  {', '.join(t.name for t in run.tags)}")


@app.command()
def compare(
    run_ids: list[str] = typer.Argument(min=2, max=4, help="Run IDs to compare"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Compare two to four runs side by side."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import MetricRepository, MetricSeriesRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            runs = []
            for rid in run_ids:
                run = _resolve_run(session, rid)
                runs.append(run)

            if json_output:
                from researchtrace.services.comparison_service import ComparisonService

                comparison_service = ComparisonService(session)
                dto = comparison_service.compare(runs)

                result = {
                    "schema_version": dto.schema_version,
                    "runs": [],
                    "comparison": {
                        "command_diff": dto.command_diff.model_dump() if dto.command_diff else None,
                        "git_diff": dto.git_diff.model_dump() if dto.git_diff else None,
                        "scalar_metric_diff": [s.model_dump() for s in dto.scalar_metric_diff],
                        "series_diff": [s.model_dump() for s in dto.series_diff],
                        "file_diff": [f.model_dump() for f in dto.file_diff],
                        "artifact_diff": [a.model_dump() for a in dto.artifact_diff],
                        "lineage_diff": dto.lineage_diff.model_dump() if dto.lineage_diff else None,
                        "warnings": dto.warnings,
                    },
                }
                for r in dto.runs:
                    result["runs"].append({
                        "id": r.id,
                        "status": r.status,
                        "command": r.command,
                        "duration_ms": r.duration_ms,
                        "exit_code": r.exit_code,
                    })
                _emit_json(result)
                return

            # Rich comparison table
            table = Table(title="Run Comparison", show_lines=True)
            table.add_column("Field", style="bold", min_width=15)
            for r in runs:
                table.add_column(f"Run {r.id[:8]}", min_width=20)

            # Status
            table.add_row("Status", *[r.status for r in runs])
            table.add_row("Command", *[r.display_command or "-" for r in runs])
            table.add_row(
                "Exit Code", *[str(r.exit_code) if r.exit_code is not None else "-" for r in runs]
            )
            table.add_row(
                "Duration",
                *[f"{r.duration_ms / 1000:.1f}s" if r.duration_ms else "-" for r in runs],
            )

            # Git
            table.add_row(
                "Git Branch",
                *[(r.git_snapshot.branch if r.git_snapshot else "-") or "-" for r in runs],
            )
            table.add_row(
                "Git Commit",
                *[
                    ((r.git_snapshot.commit_sha or "-")[:8]) if r.git_snapshot else "-"
                    for r in runs
                ],
            )
            table.add_row(
                "Git Dirty",
                *[
                    "Yes" if (r.git_snapshot and r.git_snapshot.repository_dirty) else "No"
                    for r in runs
                ],
            )

            # Metrics
            metric_repo = MetricRepository(session)
            all_metric_names: set[str] = set()
            run_metrics: dict[str, dict[str, float]] = {}
            for r in runs:
                metrics = metric_repo.get_for_run(r.id)
                run_metrics[r.id] = {}
                for m in metrics:
                    if m.numeric_value is not None:
                        all_metric_names.add(m.name)
                        run_metrics[r.id][m.name] = m.numeric_value

            for name in sorted(all_metric_names):
                values = []
                for r in runs:
                    val = run_metrics.get(r.id, {}).get(name)
                    values.append(f"{val:.6g}" if val is not None else "-")
                table.add_row(f"Metric: {name}", *values)

            console.print(table)


# Note subcommands
@note_app.command("add")
def note_add(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    text: str = typer.Argument(help="Note text"),
    kind: str = typer.Option(
        "general",
        "--kind",
        "-k",
        help="Note kind: observation, conclusion, failure_reason, next_step, general",
    ),
) -> None:
    """Add a note to a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import NoteRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            note_repo = NoteRepository(session)
            note = note_repo.add(run_id=run.id, body=text, kind=kind)
            console.print(f"[green]OK[/green] Note added (ID: {note.id[:8]})")


@note_app.command("list")
def note_list(
    run_id: str = typer.Argument(help="Run ID or prefix"),
) -> None:
    """List notes for a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import NoteRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            note_repo = NoteRepository(session)
            notes = note_repo.get_for_run(run.id)
            if not notes:
                console.print("[dim]No notes found.[/dim]")
                return

            for n in notes:
                console.print(f"  [{n.id[:8]}] [{n.kind}] {n.body}")


@note_app.command("edit")
def note_edit(
    note_id: str = typer.Argument(help="Note ID or prefix"),
    text: str = typer.Argument(help="New note text"),
) -> None:
    """Edit a note."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import NoteRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            note_repo = NoteRepository(session)
            note = note_repo.get(note_id)
            if not note:
                fail(f"Note '{note_id}' not found.", exit_code=1)
            note_repo.update(note, text)
            console.print("[green]OK[/green] Note updated.")


@note_app.command("delete")
def note_delete(
    note_id: str = typer.Argument(help="Note ID or prefix"),
) -> None:
    """Delete a note."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import NoteRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            note_repo = NoteRepository(session)
            note = note_repo.get(note_id)
            if not note:
                fail(f"Note '{note_id}' not found.", exit_code=1)
            note_repo.delete(note)
            console.print("[green]OK[/green] Note deleted.")


# Tag subcommands
@tag_app.command("add")
def tag_add(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    tag_name: str = typer.Argument(help="Tag name"),
) -> None:
    """Add a tag to a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import TagRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            tag_repo = TagRepository(session)
            tag_repo.add_to_run(run, tag_name)
            console.print(f"[green]OK[/green] Tag '{tag_name}' added to run {run_id[:8]}")


@tag_app.command("remove")
def tag_remove(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    tag_name: str = typer.Argument(help="Tag name"),
) -> None:
    """Remove a tag from a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import TagRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            tag_repo = TagRepository(session)
            removed = tag_repo.remove_from_run(run, tag_name)
            if removed:
                console.print(f"[green]OK[/green] Tag '{tag_name}' removed.")
            else:
                console.print(f"[yellow]Tag '{tag_name}' not found on run.[/yellow]")


@tag_app.command("list")
def tag_list(
    run_id: str = typer.Argument(help="Run ID or prefix"),
) -> None:
    """List tags for a run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import TagRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            tag_repo = TagRepository(session)
            tags = tag_repo.get_for_run(run)
            if not tags:
                console.print("[dim]No tags.[/dim]")
            else:
                for t in tags:
                    console.print(f"  {t.name}")


# Report subcommands
@report_app.command("weekly")
def report_weekly(
    from_date: Optional[str] = typer.Option(None, "--from", help="Start date (YYYY-MM-DD)"),
    to_date: Optional[str] = typer.Option(None, "--to", help="End date (YYYY-MM-DD)"),
    format: str = typer.Option(
        "markdown", "--format", "-f", help="Output format: markdown, html, json"
    ),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output file path"),
    tag: Optional[str] = typer.Option(None, "--tag", "-t", help="Filter by tag"),
) -> None:
    """Generate a weekly experiment report."""
    project_root = _get_project_root()
    from researchtrace.reporting.weekly_report import generate_weekly_report
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import ProjectRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    # Parse dates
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

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                fail("No project found.")

            report = generate_weekly_report(
                session=session,
                project_id=project.id,
                start_date=start_dt,
                end_date=end_dt,
                report_format=format,
                tag=tag,
            )

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report, encoding="utf-8")
        console.print(f"[green]OK[/green] Report saved to {output}")
    else:
        console.print(report)


# Privacy subcommands
@privacy_app.command("scan")
def privacy_scan(
    artifact_id: Optional[str] = typer.Option(None, "--artifact", "-a", help="Scan specific artifact ID"),
    run_id: Optional[str] = typer.Option(None, "--run", "-r", help="Scan all artifacts in a run"),
    force: bool = typer.Option(False, "--force", "-f", help="Force rescan even if already scanned"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Scan project artifacts for potential secrets."""
    project_root = _get_project_root()
    from datetime import datetime, timezone
    from researchtrace.domain.models import Artifact, RunArtifact
    from researchtrace.security.artifact_policy import ArtifactPolicy, ScanStatus
    from researchtrace.security.format_detector import ArtifactFormatDetector, FormatStatus
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import (
        ArtifactRepository,
        ProjectRepository,
        RunRepository,
    )
    from researchtrace.services.run_resolver import resolve_run_id as resolve_run

    db_path = project_root / ".researchtrace" / "researchtrace.db"
    policy = ArtifactPolicy()
    format_detector = ArtifactFormatDetector()
    scanner_version = "1.0.0"
    format_detector_version = "1.0.0"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get()
            if not project:
                fail("No project found. Run 'rtrace init'.")

            art_repo = ArtifactRepository(session)
            artifacts_to_scan = []

            if artifact_id:
                # Scan specific artifact using Resolver
                from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError
                try:
                    art = resolve_artifact_id(session, artifact_id)
                    artifacts_to_scan = [art]
                except InvalidArtifactIdError as e:
                    fail(f"Invalid artifact ID: {e}", exit_code=2)
                except ArtifactNotFoundError as e:
                    fail(str(e), exit_code=1)
                except AmbiguousArtifactIdError as e:
                    fail(str(e), exit_code=2)
            elif run_id:
                # Scan specific run
                run = resolve_run(session, run_id)
                run_artifacts = art_repo.get_for_run(run.id)
                artifacts_to_scan = [a for _, a in run_artifacts]
            else:
                # Scan latest run (backward compatibility)
                run_repo = RunRepository(session)
                runs = run_repo.list_runs(project.id, limit=1)
                if not runs:
                    console.print("[dim]No runs to scan.[/dim]")
                    return
                run_artifacts = art_repo.get_for_run(runs[0].id)
                artifacts_to_scan = [a for _, a in run_artifacts]

            results = []
            for art in artifacts_to_scan:
                if art.original_relative_path.startswith("<"):
                    continue  # Skip internal artifacts

                # Check if should skip
                if not force and art.scanner_version == scanner_version and art.scanned_at:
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
                    store_path = project_root / ".researchtrace" / "objects" / art.object_store_path
                    if store_path.exists():
                        file_path = store_path
                        evidence_source = "object_store"

                if file_path is None:
                    file_path = project_root / art.original_relative_path
                    if file_path.exists():
                        evidence_source = "file"
                    else:
                        art.scan_status = "not_scanned"
                        art.content_risk = "unknown"
                        art.storage_decision = "metadata_only"
                        art.export_decision = "metadata_only"
                        art.decision_reason = f"No evidence available - {evidence_source}"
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

                # Update artifact
                art.format_status = format_result.status.value
                art.detected_format = format_result.detected_format
                art.format_detector_version = format_detector_version

                art.classification = decision.sensitivity.value
                art.content_risk = decision.scan_status.value
                art.scan_status = "scanned"
                art.policy_decision = decision.decision.value
                art.storage_decision = decision.decision.value
                art.export_decision = decision.decision.value
                art.decision_reason = decision.reason
                art.scanner_version = scanner_version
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
                    "evidence_source": evidence_source,
                })

            session.flush()

            if json_output:
                _emit_json({"total": len(results), "scanner_version": scanner_version, "force_used": force, "results": results})
            else:
                for r in results:
                    if r.get("skipped"):
                        console.print(f"  - {r['path']}: {r['reason']}")
                    else:
                        icon = {"clean": "v", "secrets_found": "x", "too_large": "!", "not_scanned": "?"}.get(r.get("scan_status", "not_scanned"), "?")
                        console.print(f"  {icon} {r['path']}: {r.get('storage_decision', 'unknown')} ({r.get('decision_reason', '')})")


@privacy_app.command("explain")
def privacy_explain(
    artifact_id: str = typer.Argument(help="Artifact ID (canonical, 32-char hex, or unique prefix)"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Show detailed privacy analysis for a specific artifact."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.storage.repositories import ArtifactRepository

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            # Use unified Resolver for artifact ID
            from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError, AmbiguousArtifactIdError, InvalidArtifactIdError
            try:
                art = resolve_artifact_id(session, artifact_id)
            except InvalidArtifactIdError as e:
                fail(f"Invalid artifact ID: {e}", exit_code=2)
            except ArtifactNotFoundError as e:
                fail(str(e), exit_code=1)
            except AmbiguousArtifactIdError as e:
                fail(str(e), exit_code=2)

            result = {
                "artifact_id": art.id,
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
                "evidence_source": "object_store" if art.object_store_path else "file" if Path(project_root / art.original_relative_path).exists() else "metadata_only",
            }

            if json_output:
                _emit_json(result)
            else:
                console.print(f"[bold]Artifact: {result['path']}[/bold]")
                console.print(f"  ID: {result['artifact_id'][:12]}...")
                console.print(f"  Class: {result['artifact_class'] or 'not classified'}")
                console.print(f"  Format Status: {result['format_status'] or 'not detected'}")
                console.print(f"  Detected Format: {result['detected_format'] or 'unknown'}")
                console.print(f"  Content Risk: {result['content_risk'] or 'unknown'}")
                console.print(f"  Scan Status: {result['scan_status'] or 'not scanned'}")
                console.print(f"  Storage Decision: {result['storage_decision'] or 'unknown'}")
                console.print(f"  Export Decision: {result['export_decision'] or 'unknown'}")
                console.print(f"  Decision Reason: {result['decision_reason'] or 'no reason'}")
                console.print(f"  Scanner Version: {result['scanner_version'] or 'not scanned'}")
                console.print(f"  Format Detector Version: {result['format_detector_version'] or 'not scanned'}")
                console.print(f"  Scanned At: {result['scanned_at'] or 'not scanned'}")
                console.print(f"  Evidence Source: {result['evidence_source']}")


@app.command()
def export(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    output: Path = typer.Option(Path("run-bundle.zip"), "--output", "-o", help="Output zip path"),
    allow_sensitive: bool = typer.Option(False, "--allow-sensitive", help="Allow exporting sensitive artifacts"),
) -> None:
    """Export a run as a self-contained bundle."""
    project_root = _get_project_root()
    from researchtrace.exceptions import (
        AmbiguousRunIdError,
        InvalidRunIdError,
        RunNotFoundError,
    )
    from researchtrace.services.export_service import export_run

    db_path = project_root / ".researchtrace" / "researchtrace.db"
    try:
        export_path = export_run(project_root, db_path, run_id, output, allow_sensitive=allow_sensitive)
    except AmbiguousRunIdError as e:
        fail(str(e), exit_code=2)
    except InvalidRunIdError as e:
        fail(str(e), exit_code=2)
    except RunNotFoundError as e:
        fail(str(e), exit_code=1)
    except ValueError as e:
        fail(str(e))
    console.print(f"[green]OK[/green] Run exported to {export_path}")


@app.command("export-verify")
def export_verify(
    bundle_path: Path = typer.Argument(help="Path to export bundle ZIP"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Verify integrity and privacy compliance of an export bundle."""
    from researchtrace.services.export_service import verify_export_bundle

    result = verify_export_bundle(bundle_path)

    if json_output:
        _emit_json(result)
    else:
        if result["valid"]:
            console.print(f"[green]Bundle valid[/green] - {result['checked_objects']} objects verified")
            if result["warnings"]:
                console.print("[yellow]Warnings:[/yellow]")
                for w in result["warnings"]:
                    console.print(f"  ! {w}")
        else:
            console.print(f"[red]Bundle invalid[/red] - {len(result['errors'])} errors found")
            console.print("[red]Errors:[/red]")
            for e in result["errors"]:
                console.print(f"  x {e}")
            if result["warnings"]:
                console.print("[yellow]Warnings:[/yellow]")
                for w in result["warnings"]:
                    console.print(f"  ! {w}")

    if not result["valid"]:
        raise SystemExit(1)


@app.command()
def replay(
    run_id: str = typer.Argument(help="Run ID or prefix"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show command without executing"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Execute without confirmation"),
) -> None:
    """Replay a previous run."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session

    db_path = project_root / ".researchtrace" / "researchtrace.db"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            run = _resolve_run(session, run_id)

            console.print(f"[bold]Original command:[/bold] {run.display_command}")
            console.print(f"[bold]Working directory:[/bold] {run.cwd}")

            if run.git_snapshot:
                console.print(f"[bold]Original branch:[/bold] {run.git_snapshot.branch or '-'}")
                console.print(
                    f"[bold]Original commit:[/bold] {(run.git_snapshot.commit_sha or '-')[:12]}"
                )

            if dry_run:
                console.print("\n[yellow]Dry run — command not executed.[/yellow]")
                return

            if not yes:
                confirm = typer.confirm("Execute this command?", default=False)
                if not confirm:
                    console.print("Aborted.")
                    return

    # Execute the replay as a new run
    import json

    command = json.loads(run.command_json) if run.command_json else run.display_command.split()
    from researchtrace.services.run_service import RunService

    svc = RunService(project_root)
    new_run_id = svc.execute_run(
        command=command,
        name=f"Replay of {run_id[:8]}",
        replay_of_run_id=run.id,
    )


@app.command()
def doctor(
    repair: bool = typer.Option(False, "--repair", help="Attempt safe repairs"),
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Check project health and diagnose issues."""
    project_root = _get_project_root()
    from researchtrace.services.doctor_service import DoctorService

    svc = DoctorService(project_root)
    checks = svc.run_checks(repair=repair)

    if json_output:
        _emit_json(checks)
    else:
        for check in checks:
            status_icon = {
                "ok": "[green]OK[/green]",
                "warning": "[yellow]![/yellow]",
                "error": "[red]X[/red]",
            }.get(check["status"], "?")
            console.print(f"  {status_icon} {check['name']}: {check['message']}")

    # Return non-zero if any errors
    has_errors = any(c["status"] == "error" for c in checks)
    if has_errors:
        raise typer.Exit(1)


@app.command("open")
def open_cmd(
    host: str = typer.Option("127.0.0.1", "--host", help="Host to bind"),
    port: int = typer.Option(0, "--port", "-p", help="Port (0 for auto)"),
    no_browser: bool = typer.Option(False, "--no-browser", help="Don't open browser"),
) -> None:
    """Start the local web interface."""
    import uvicorn
    from researchtrace.api.app import create_app

    project_root = _get_project_root()
    app_obj = create_app(project_root)

    if port == 0:
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("", 0))
            port = s.getsockname()[1]

    if not no_browser:
        import webbrowser

        url = f"http://{host}:{port}"
        # Open browser after a short delay
        import threading

        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    console.print(f"[bold]ResearchTrace UI:[/bold] http://{host}:{port}")
    uvicorn.run(app_obj, host=host, port=port, log_level="warning")


# Storage subcommands
@storage_app.command("stats")
def storage_stats(
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Show storage statistics."""
    project_root = _get_project_root()
    from researchtrace.services.storage_service import StorageService
    svc = StorageService(project_root)
    stats = svc.stats()
    if json_output:
        _emit_json(stats)
    else:
        console.print("[bold]Storage Statistics[/bold]")
        console.print(f"  Project: {stats.get('project_name', 'N/A')}")
        console.print(f"  Database: {stats.get('db_size_bytes', 0) / 1024:.1f} KB")
        console.print(f"  Objects: {stats.get('object_count', 0)} ({stats.get('total_size', 0) / 1024:.1f} KB)")
        console.print(f"  Referenced: {stats.get('referenced_objects', 0)}")
        console.print(f"  Unreferenced: {stats.get('unreferenced_objects', 0)}")
        console.print(f"  Missing: {stats.get('missing_objects', 0)}")
        console.print(f"  Orphan DB records: {stats.get('orphan_database_records', 0)}")
        console.print(f"  Reclaimable: {stats.get('reclaimable_size', 0) / 1024:.1f} KB")
        console.print(f"  Running runs: {stats.get('running_run_count', 0)}")
        if stats.get("warnings"):
            for w in stats["warnings"]:
                console.print(f"  [yellow]Warning: {w}[/yellow]")


@storage_app.command("gc")
def storage_gc(
    dry_run: bool = typer.Option(True, "--dry-run/--confirm", help="Dry run (default) or confirm delete"),
    confirm: bool = typer.Option(False, "--confirm-delete", help="Actually delete unreferenced objects"),
) -> None:
    """Garbage collect unreferenced objects."""
    project_root = _get_project_root()
    from researchtrace.services.storage_service import StorageService
    svc = StorageService(project_root)

    if dry_run and not confirm:
        result = svc.execute_gc(confirm=False, dry_run=True)
    else:
        result = svc.execute_gc(confirm=True, dry_run=False)

    if result.get("status") == "error":
        fail(result.get("message", "GC failed"), exit_code=1)

    if result.get("status") == "completed":
        console.print(f"[green]OK[/green] GC completed: {result.get('removed_count', 0)} removed, {result.get('skipped_count', 0)} skipped")
        return

    # Plan result (dry_run)
    candidates = result.get("candidate_objects", [])
    if not candidates:
        console.print("[green]OK[/green] No unreferenced objects found.")
        return
    console.print(f"Found {len(candidates)} unreferenced object(s), {result.get('reclaimable_size', 0) / 1024:.1f} KB reclaimable")
    if not confirm:
        console.print("[yellow]Dry run -- use --confirm to actually delete.[/yellow]")


@storage_app.command("vacuum")
def storage_vacuum(
    confirm: bool = typer.Option(False, "--confirm", help="Actually vacuum the database"),
) -> None:
    """Vacuum the database to reclaim space."""
    project_root = _get_project_root()
    from researchtrace.services.storage_service import StorageService
    svc = StorageService(project_root)
    result = svc.vacuum(confirm=confirm)

    if result.get("status") == "error":
        fail(result.get("message", "Vacuum failed"), exit_code=1)

    if result.get("status") == "no_database":
        console.print("[yellow]No database found.[/yellow]")
        return

    if result.get("status") == "vacuumed":
        freed = result.get("freed_bytes", 0)
        console.print(f"[green]OK[/green] Database vacuumed. Freed: {freed / 1024:.1f} KB")
        return

    if not confirm:
        console.print("[yellow]Use --confirm to actually vacuum.[/yellow]")


@storage_app.command("orphan-report")
def storage_orphan_report(
    json_output: bool = typer.Option(False, "--json", help="JSON output"),
) -> None:
    """Report orphaned objects and database records."""
    project_root = _get_project_root()
    from researchtrace.services.storage_service import StorageService
    svc = StorageService(project_root)
    result = svc.find_orphans()

    if json_output:
        _emit_json(result)
    else:
        summary = result.get("summary", {})
        console.print("[bold]Orphan Report[/bold]")
        console.print(f"  Unreferenced objects: {len(result.get('unreferenced_objects', []))}")
        console.print(f"  Missing objects: {len(result.get('missing_objects', []))}")
        console.print(f"  Orphan artifact records: {len(result.get('orphan_artifact_records', []))}")
        console.print(f"  Orphan log references: {len(result.get('orphan_log_references', []))}")
        console.print(f"  Stale temp objects: {len(result.get('stale_temporary_objects', []))}")
        console.print(f"  Total issues: {summary.get('total_issues', 0)}")


# Experiment Group subcommands
@groups_app.command("create")
def group_create(
    name: str = typer.Argument(help="Group name"),
    type: str = typer.Option("custom", "--type", "-t", help="Group type: baseline, ablation, model_family, dataset, paper_table, research_question, custom"),
    description: Optional[str] = typer.Option(None, "--description", "-d"),
):
    """Create an experiment group."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            group = svc.create_group(name=name, group_type=type, description=description)
            console.print(f"[green]OK[/green] Group created: {group.id[:8]} ({name})")


@groups_app.command("list")
def group_list():
    """List experiment groups."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            groups = svc.list_groups()
            if not groups:
                console.print("[dim]No experiment groups.[/dim]")
                return
            for g in groups:
                console.print(f"  {g.id[:8]}  {g.group_type:15s}  {g.name}")


@groups_app.command("show")
def group_show(group_id: str = typer.Argument(help="Group ID or prefix")):
    """Show experiment group details."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                group = resolver.resolve_group(session, group_id)
            except RunNotFoundError:
                fail(f"Group '{group_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            _emit_json({
                "id": group.id,
                "name": group.name,
                "type": group.group_type,
                "description": group.description,
                "created_at": str(group.created_at) if group.created_at else None,
                "members": [{"run_id": m.run_id, "role": m.role} for m in group.members],
            })


@groups_app.command("add-run")
def group_add_run(
    group_id: str = typer.Argument(help="Group ID"),
    run_id: str = typer.Argument(help="Run ID"),
    role: Optional[str] = typer.Option(None, "--role", "-r"),
):
    """Add a run to an experiment group."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                group = resolver.resolve_group(session, group_id)
            except RunNotFoundError:
                fail(f"Group '{group_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            svc = ResearchService(session)
            run = _resolve_run(session, run_id)
            try:
                svc.add_run_to_group(group.id, run.id, role=role)
            except RunNotFoundError as e:
                fail(str(e))
            console.print(f"[green]OK[/green] Run {run.id[:8]} added to group.")


@groups_app.command("remove-run")
def group_remove_run(
    group_id: str = typer.Argument(help="Group ID"),
    run_id: str = typer.Argument(help="Run ID"),
):
    """Remove a run from an experiment group."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                group = resolver.resolve_group(session, group_id)
            except RunNotFoundError:
                fail(f"Group '{group_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            svc = ResearchService(session)
            removed = svc.remove_run_from_group(group.id, run_id)
            if removed:
                console.print(f"[green]OK[/green] Run removed from group.")
            else:
                fail(f"Run '{run_id}' not found in group.")


@groups_app.command("delete")
def group_delete(group_id: str = typer.Argument(help="Group ID")):
    """Delete an experiment group."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                group = resolver.resolve_group(session, group_id)
            except RunNotFoundError:
                fail(f"Group '{group_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            session.delete(group)
            session.flush()
            console.print(f"[green]OK[/green] Group deleted.")


# Research Decision subcommands
@decisions_app.command("add")
def decision_add(
    question: str = typer.Argument(help="Research question"),
    decision: str = typer.Argument(help="Decision made"),
    rationale: Optional[str] = typer.Option(None, "--rationale", "-r"),
):
    """Record a research decision."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            obj = svc.create_decision(question=question, decision=decision, rationale=rationale)
            console.print(f"[green]OK[/green] Decision recorded: {obj.id[:8]}")


@decisions_app.command("list")
def decision_list():
    """List research decisions."""
    project_root = _get_project_root()
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            decisions = svc.list_decisions()
            if not decisions:
                console.print("[dim]No research decisions.[/dim]")
                return
            for d in decisions:
                console.print(f"  {d.id[:8]}  {d.status:10s}  {d.question[:50]}")


@decisions_app.command("show")
def decision_show(decision_id: str = typer.Argument(help="Decision ID")):
    """Show research decision details."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                decision = resolver.resolve_decision(session, decision_id)
            except RunNotFoundError:
                fail(f"Decision '{decision_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            _emit_json({
                "id": decision.id,
                "question": decision.question,
                "decision": decision.decision,
                "rationale": decision.rationale,
                "status": decision.status,
                "evidence": [{"run_id": e.run_id, "type": e.evidence_type} for e in decision.evidence_links],
            })


@decisions_app.command("link-evidence")
def decision_link_evidence(
    decision_id: str = typer.Argument(help="Decision ID"),
    run_id: str = typer.Argument(help="Run ID to link as evidence"),
    type: str = typer.Option("supporting", "--type", "-t"),
):
    """Link a run as evidence for a decision."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    from researchtrace.exceptions import (
        AmbiguousRunIdError,
        InvalidRunIdError,
        RunNotFoundError,
    )
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                decision = resolver.resolve_decision(session, decision_id)
            except RunNotFoundError:
                fail(f"Decision '{decision_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            except InvalidRunIdError as e:
                fail(str(e), exit_code=2)
            svc = ResearchService(session)
            try:
                svc.link_evidence(decision.id, run_id, evidence_type=type)
            except RunNotFoundError as e:
                fail(str(e))
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            except InvalidRunIdError as e:
                fail(str(e), exit_code=2)
            console.print(f"[green]OK[/green] Evidence linked to decision.")


@decisions_app.command("unlink-evidence")
def decision_unlink_evidence(
    decision_id: str = typer.Argument(help="Decision ID"),
    run_id: str = typer.Argument(help="Run ID"),
):
    """Remove evidence from a decision."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            from researchtrace.services.research_service import ResearchService
            from researchtrace.services.entity_resolver import EntityResolver
            from researchtrace.exceptions import (
                AmbiguousRunIdError,
                InvalidRunIdError,
                RunNotFoundError,
            )
            resolver = EntityResolver()
            svc = ResearchService(session)
            try:
                removed = svc.unlink_evidence(decision_id, run_id)
                if removed:
                    console.print("[green]OK[/green] Evidence removed from decision.")
                else:
                    console.print("[green]OK[/green] Evidence was already unlinked.")
            except RunNotFoundError as e:
                fail(str(e))
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            except InvalidRunIdError as e:
                fail(str(e), exit_code=2)


@decisions_app.command("supersede")
def decision_supersede(decision_id: str = typer.Argument(help="Decision ID")):
    """Mark a decision as superseded."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                decision = resolver.resolve_decision(session, decision_id)
            except RunNotFoundError:
                fail(f"Decision '{decision_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            decision.status = "superseded"
            session.flush()
            console.print(f"[green]OK[/green] Decision marked as superseded.")


@decisions_app.command("delete")
def decision_delete(decision_id: str = typer.Argument(help="Decision ID")):
    """Delete a research decision."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                decision = resolver.resolve_decision(session, decision_id)
            except RunNotFoundError:
                fail(f"Decision '{decision_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            session.delete(decision)
            session.flush()
            console.print(f"[green]OK[/green] Decision deleted.")


# Failure memory management
failures_app = typer.Typer(help="Failure memory management.")
app.add_typer(failures_app, name="failure")


@failures_app.command("add")
def failure_add(
    category: str = typer.Argument(help="Category: convergence, data, config, resource, code, unknown"),
    title: Optional[str] = typer.Option(None, "--title"),
    symptom: Optional[str] = typer.Option(None, "--symptom"),
    root_cause: Optional[str] = typer.Option(None, "--cause", "-c"),
    attempt: Optional[str] = typer.Option(None, "--attempt"),
    result: Optional[str] = typer.Option(None, "--result"),
    retry_condition: Optional[str] = typer.Option(None, "--retry-condition"),
    run_id: Optional[str] = typer.Option(None, "--run", "-r"),
):
    """Record a failure."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import (
        AmbiguousRunIdError,
        InvalidRunIdError,
        RunNotFoundError,
    )
    from researchtrace.services.research_service import ResearchService
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            kwargs = {
                key: value
                for key, value in {
                    "title": title,
                    "symptom": symptom,
                    "root_cause": root_cause,
                    "attempt": attempt,
                    "result": result,
                    "retry_condition": retry_condition,
                    "run_id": run_id,
                }.items()
                if value is not None
            }
            try:
                failure = svc.create_failure(category, **kwargs)
            except AmbiguousRunIdError as exc:
                fail(str(exc), exit_code=2)
            except InvalidRunIdError as exc:
                fail(str(exc), exit_code=2)
            except RunNotFoundError as exc:
                fail(str(exc))
            console.print(f"[green]OK[/green] Failure recorded: {failure.id[:8]}")


@failures_app.command("list")
def failure_list():
    """List recorded failures."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.services.research_service import ResearchService
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            svc = ResearchService(session)
            failures = svc.list_failures()
            if not failures:
                console.print("[dim]No failures recorded.[/dim]")
                return
            for f in failures:
                console.print(f"  {f.id[:8]}  {f.failure_category:15s}  {(f.root_cause or '-')[:50]}")


@failures_app.command("show")
def failure_show(failure_id: str = typer.Argument(help="Failure ID")):
    """Show failure details."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                failure = resolver.resolve_failure(session, failure_id)
            except RunNotFoundError:
                fail(f"Failure '{failure_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            _emit_json({
                "id": failure.id,
                "run_id": failure.run_id,
                "title": failure.title,
                "category": failure.failure_category,
                "symptom": failure.symptom,
                "root_cause": failure.root_cause,
                "attempt": failure.attempt,
                "result": failure.result,
                "retry_condition": failure.retry_condition,
                "status": failure.status,
                "created_at": failure.created_at,
                "updated_at": failure.updated_at,
            })


@failures_app.command("update")
def failure_update(
    failure_id: str = typer.Argument(help="Failure ID"),
    title: Optional[str] = typer.Option(None, "--title"),
    category: Optional[str] = typer.Option(None, "--category"),
    symptom: Optional[str] = typer.Option(None, "--symptom"),
    root_cause: Optional[str] = typer.Option(None, "--cause", "-c"),
    attempt: Optional[str] = typer.Option(None, "--fix", "-f"),
    result: Optional[str] = typer.Option(None, "--result", "-r"),
    retry_condition: Optional[str] = typer.Option(None, "--retry-condition"),
    status: Optional[str] = typer.Option(None, "--status"),
):
    """Update a failure record."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    from researchtrace.services.research_service import ResearchService
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                failure = resolver.resolve_failure(session, failure_id)
            except RunNotFoundError:
                fail(f"Failure '{failure_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            updates = {
                "title": title,
                "failure_category": category,
                "symptom": symptom,
                "root_cause": root_cause,
                "attempt": attempt,
                "result": result,
                "retry_condition": retry_condition,
                "status": status,
            }
            svc = ResearchService(session)
            svc.update_failure(
                failure.id,
                **{key: value for key, value in updates.items() if value is not None},
            )
            console.print(f"[green]OK[/green] Failure updated.")


@failures_app.command("delete")
def failure_delete(failure_id: str = typer.Argument(help="Failure ID")):
    """Delete a failure record."""
    from researchtrace.storage.database import ProjectDatabase, get_session
    from researchtrace.exceptions import RunNotFoundError, AmbiguousRunIdError
    from researchtrace.services.entity_resolver import EntityResolver
    resolver = EntityResolver()
    project_root = _get_project_root()
    db_path = project_root / ".researchtrace" / "researchtrace.db"
    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            try:
                failure = resolver.resolve_failure(session, failure_id)
            except RunNotFoundError:
                fail(f"Failure '{failure_id}' not found.")
            except AmbiguousRunIdError as e:
                fail(str(e), exit_code=2)
            session.delete(failure)
            session.flush()
            console.print(f"[green]OK[/green] Failure deleted.")


def _parse_size(size_str: str) -> int:
    """Parse a human-readable size string like '25MB' into bytes."""
    size_str = size_str.strip().upper()
    multipliers = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
    for suffix, mult in sorted(multipliers.items(), key=lambda x: -len(x[0])):
        if size_str.endswith(suffix):
            return int(float(size_str[: -len(suffix)]) * mult)
    return int(size_str)


if __name__ == "__main__":
    app()
