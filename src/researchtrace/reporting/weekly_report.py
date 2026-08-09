"""Weekly report generation."""

from __future__ import annotations

import html as html_module
import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, desc
from sqlalchemy.orm import Session

from researchtrace.domain.models import Metric, Note, Run


def generate_weekly_report(
    session: Session,
    project_id: str,
    start_date: datetime,
    end_date: datetime,
    report_format: str = "markdown",
    tag: Optional[str] = None,
) -> str:
    """Generate a deterministic weekly report grounded in recorded data."""
    # Query runs in date range
    query = session.query(Run).filter(
        Run.project_id == project_id,
        Run.created_at >= start_date,
        Run.created_at <= end_date,
    )

    if tag:
        from researchtrace.domain.models import Tag, RunTag

        query = (
            query.join(RunTag, RunTag.run_id == Run.id)
            .join(Tag, Tag.id == RunTag.tag_id)
            .filter(Tag.normalized_name == tag.lower())
        )

    runs = query.order_by(desc(Run.created_at)).all()

    if report_format == "json":
        return _generate_json_report(runs, session, start_date, end_date)
    elif report_format == "html":
        return _generate_html_report(runs, session, start_date, end_date)
    else:
        return _generate_markdown_report(runs, session, start_date, end_date)


def _generate_markdown_report(
    runs: list[Run],
    session: Session,
    start_date: datetime,
    end_date: datetime,
) -> str:
    """Generate a markdown weekly report."""
    lines = [
        "# ResearchTrace Weekly Report",
        "",
        f"**Period:** {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
    ]

    # Summary
    total = len(runs)
    succeeded = sum(1 for r in runs if r.status == "succeeded")
    failed = sum(1 for r in runs if r.status == "failed")
    interrupted = sum(1 for r in runs if r.status == "interrupted")
    total_duration_ms = sum(r.duration_ms or 0 for r in runs)

    lines += [
        "## Summary",
        "",
        f"- **Total runs:** {total}",
        f"- **Succeeded:** {succeeded}",
        f"- **Failed:** {failed}",
        f"- **Interrupted:** {interrupted}",
        f"- **Total runtime:** {_format_duration(total_duration_ms)}",
        "",
    ]

    if not runs:
        lines += ["No runs recorded in this period.", ""]
        return "\n".join(lines)

    # Run details
    lines += ["## Runs", ""]
    for run in runs:
        status_emoji = {
            "succeeded": "OK",
            "failed": "X",
            "interrupted": "!",
            "running": "...",
        }.get(run.status, "?")
        duration = _format_duration(run.duration_ms) if run.duration_ms else "-"
        lines.append(
            f"- [{status_emoji}] **{run.id[:8]}** — {run.display_command or '(no command)'} ({duration})"
        )
        if run.name:
            lines.append(f"  - Name: {run.name}")
        if run.tags:
            lines.append(f"  - Tags: {', '.join(t.name for t in run.tags)}")
    lines.append("")

    # Metrics — query with explicit ordering by run time so first/last are correct
    run_ids = [r.id for r in runs]
    all_metrics = (
        (
            session.query(Metric, Run)
            .join(Run, Metric.run_id == Run.id)
            .filter(Metric.run_id.in_(run_ids))
            .order_by(Run.created_at.asc())
            .all()
        )
        if run_ids
        else []
    )
    metric_names = sorted(set(m.name for m, _ in all_metrics))

    if metric_names:
        lines += ["## Notable Metrics", ""]
        for name in metric_names:
            values = [
                (run.id[:8], m.numeric_value)
                for m, run in all_metrics
                if m.name == name and m.numeric_value is not None
            ]
            if values:
                # First entry is earliest (ordered asc), last entry is latest
                earliest_run_id, earliest_val = values[0]
                latest_run_id, latest_val = values[-1]
                if len(values) > 1:
                    delta = latest_val - earliest_val
                    lines.append(
                        f"- **{name}:** {latest_val:.6g} (Δ {delta:+.6g} from {earliest_val:.6g})"
                    )
                else:
                    lines.append(f"- **{name}:** {latest_val:.6g} (run {latest_run_id})")
        lines.append("")

    # Notes
    all_notes = (
        session.query(Note)
        .filter(
            Note.run_id.in_([r.id for r in runs]),
            Note.kind.in_(["conclusion", "failure_reason", "next_step"]),
        )
        .all()
    )

    if all_notes:
        lines += ["## Notes", ""]
        for note in all_notes:
            lines.append(f"- [{note.kind}] {note.body}")
        lines.append("")

    # Evidence Model data
    from researchtrace.domain.models import MetricSeries, MetricPoint, MetricEvidence
    from researchtrace.domain.research import ExperimentGroup, ResearchDecision, FailureMemory

    # Get experiment groups active in period
    groups = session.query(ExperimentGroup).all()
    active_groups = [{"name": g.name, "type": g.group_type, "members": len(g.members)} for g in groups if g.members]

    # Get research decisions
    decisions = session.query(ResearchDecision).filter(
        ResearchDecision.created_at >= start_date,
        ResearchDecision.created_at <= end_date,
    ).all()

    # Get failure memory
    failures = session.query(FailureMemory).all()
    recent_failures = [f for f in failures if f.created_at and f.created_at >= start_date]

    # Get metric series with final selection using unified service
    from researchtrace.domain.models import MetricSeries, MetricPoint, MetricEvidence
    from researchtrace.domain.research import ExperimentGroup, ResearchDecision, FailureMemory
    from researchtrace.services.metric_selection import select_final_point

    # Get experiment groups active in period
    groups = session.query(ExperimentGroup).all()
    active_groups = [{"name": g.name, "type": g.group_type, "members": len(g.members)} for g in groups if g.members]

    # Get research decisions
    decisions = session.query(ResearchDecision).filter(
        ResearchDecision.created_at >= start_date,
        ResearchDecision.created_at <= end_date,
    ).all()

    # Get failure memory
    failures = session.query(FailureMemory).all()
    recent_failures = [f for f in failures if f.created_at and f.created_at >= start_date]

    # Get metric series with final selection using unified service
    series_list = session.query(MetricSeries).filter(
        MetricSeries.run_id.in_([r.id for r in runs])
    ).all()

    metric_finals = []
    for s in series_list:
        points = session.query(MetricPoint).filter(MetricPoint.series_id == s.id).all()
        if points:
            # Use unified FinalMetricSelectionService
            point_dicts = [
                {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                 "numeric_value": p.numeric_value, "text_value": p.text_value,
                 "conflict_status": p.conflict_status,
                 "recorded_at": str(p.recorded_at) if p.recorded_at else None}
                for p in points
            ]
            sel = select_final_point(point_dicts, name=s.name)
            metric_finals.append({
                "name": s.name,
                "unit": s.unit,
                "direction": s.direction,
                "final_value": sel.final_value,
                "final_step": sel.final_step,
                "final_epoch": sel.final_epoch,
                "final_status": "conflicting" if sel.has_conflicts else "resolved",
                "selection_reason": sel.selection_reason,
                "conflicts": sel.has_conflicts,
                "point_count": len(points),
            })

    if active_groups:
        lines += ["## Experiment Groups", ""]
        for g in active_groups:
            lines.append(f"- **{g['name']}** ({g['type']}): {g['members']} runs")
        lines.append("")

    if metric_finals:
        lines += ["## Metric Final Values", ""]
        for mf in metric_finals:
            conflict_mark = " ⚠️" if mf["conflicts"] else ""
            lines.append(f"- **{mf['name']}**: {mf['final_value']}{conflict_mark} ({mf['point_count']} points)")
        lines.append("")

    if decisions:
        lines += ["## Research Decisions", ""]
        for d in decisions:
            lines.append(f"- [{d.status}] {d.question} → {d.decision}")
        lines.append("")

    if recent_failures:
        lines += ["## Failure Memory", ""]
        for f in recent_failures:
            lines.append(f"- [{f.failure_category}] {f.root_cause or '-'}")
        lines.append("")

    # Conclusion
    if not all_notes and not metric_names and not active_groups and not metric_finals and not decisions and not recent_failures:
        lines += ["No grounded metric changes or annotations were recorded in this period.", ""]

    return "\n".join(lines)


def _generate_json_report(
    runs: list[Run],
    session: Session,
    start_date: datetime,
    end_date: datetime,
) -> str:
    """Generate a JSON weekly report with complete data."""
    from researchtrace.domain.models import MetricSeries, MetricPoint
    from researchtrace.domain.research import ExperimentGroup, ResearchDecision, FailureMemory
    from researchtrace.services.metric_selection import select_final_point

    # Collect metric finals
    series_list = session.query(MetricSeries).filter(
        MetricSeries.run_id.in_([r.id for r in runs])
    ).all() if runs else []

    metric_finals = []
    for s in series_list:
        points = session.query(MetricPoint).filter(MetricPoint.series_id == s.id).all()
        if points:
            point_dicts = [
                {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                 "numeric_value": p.numeric_value, "text_value": p.text_value,
                 "conflict_status": p.conflict_status,
                 "recorded_at": str(p.recorded_at) if p.recorded_at else None}
                for p in points
            ]
            sel = select_final_point(point_dicts, name=s.name)
            metric_finals.append({
                "name": s.name, "unit": s.unit, "direction": s.direction,
                "final_value": sel.final_value, "final_step": sel.final_step,
                "final_epoch": sel.final_epoch, "selection_reason": sel.selection_reason,
                "has_conflicts": sel.has_conflicts, "point_count": len(points),
            })

    # Collect research data
    groups = [{"name": g.name, "type": g.group_type, "member_count": len(g.members)} for g in session.query(ExperimentGroup).all() if g.members]
    decisions = [{"question": d.question, "decision": d.decision, "status": d.status} for d in session.query(ResearchDecision).filter(ResearchDecision.created_at >= start_date, ResearchDecision.created_at <= end_date).all()]
    failures = [{"failure_category": f.failure_category, "root_cause": f.root_cause, "status": f.status} for f in session.query(FailureMemory).all() if f.created_at and f.created_at >= start_date]

    data = {
        "report_type": "weekly",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_runs": len(runs),
            "succeeded": sum(1 for r in runs if r.status == "succeeded"),
            "failed": sum(1 for r in runs if r.status == "failed"),
            "interrupted": sum(1 for r in runs if r.status == "interrupted"),
            "total_duration_ms": sum(r.duration_ms or 0 for r in runs),
        },
        "runs": [
            {
                "id": r.id,
                "status": r.status,
                "command": r.display_command,
                "duration_ms": r.duration_ms,
                "exit_code": r.exit_code,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "tags": [t.name for t in r.tags],
            }
            for r in runs
        ],
        "metric_finals": metric_finals,
        "experiment_groups": groups,
        "research_decisions": decisions,
        "failure_memory": failures,
    }
    return json.dumps(data, indent=2)


def _generate_html_report(
    runs: list[Run],
    session: Session,
    start_date: datetime,
    end_date: datetime,
) -> str:
    """Generate an HTML weekly report."""
    md = _generate_markdown_report(runs, session, start_date, end_date)
    # Simple markdown-to-html conversion
    html_lines = [
        "<!DOCTYPE html>",
        "<html><head><meta charset='utf-8'><title>ResearchTrace Weekly Report</title>",
        "<style>body{font-family:system-ui;max-width:800px;margin:2em auto;padding:0 1em;line-height:1.6;}",
        "h1{border-bottom:2px solid #333;}h2{color:#555;margin-top:1.5em;}",
        "ul{padding-left:1.5em;}li{margin:0.3em 0;}</style></head><body>",
    ]
    for line in md.split("\n"):
        if line.startswith("# "):
            html_lines.append(f"<h1>{html_module.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            html_lines.append(f"<h2>{html_module.escape(line[3:])}</h2>")
        elif line.startswith("- "):
            html_lines.append(f"<ul><li>{_md_inline(line[2:])}</li></ul>")
        elif line.startswith("**") and line.endswith("**"):
            html_lines.append(f"<p><strong>{html_module.escape(line[2:-2])}</strong></p>")
        elif line.strip():
            html_lines.append(f"<p>{_md_inline(line)}</p>")
    html_lines.append("</body></html>")
    return "\n".join(html_lines)


def _md_inline(text: str) -> str:
    """Basic markdown inline formatting with HTML escaping."""
    import re

    # First escape HTML special chars
    text = html_module.escape(text)
    # Then apply markdown formatting (safe because we already escaped)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    return text


def _format_duration(ms: int) -> str:
    """Format duration in milliseconds to human-readable string."""
    if ms < 1000:
        return f"{ms}ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = seconds / 60
    if minutes < 60:
        return f"{minutes:.1f}m"
    hours = minutes / 60
    return f"{hours:.1f}h"
