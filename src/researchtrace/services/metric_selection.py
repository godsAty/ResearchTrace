"""Unified metric final-point selection service.

Provides deterministic rules for selecting the "final" value from a metric series.
Used by CLI, API, Compare, Report, Export, and Web.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class FinalMetricSelection:
    """Result of final-point selection for a metric series."""

    name: str
    final_value: Optional[float] = None
    final_text: Optional[str] = None
    final_step: Optional[int] = None
    final_epoch: Optional[int] = None
    point_count: int = 0
    has_conflicts: bool = False
    selection_reason: str = ""


def select_final_point(points: list[dict], name: str = "") -> FinalMetricSelection:
    """Select the final point from a series of metric points.

    Rules:
    1. Points with step/epoch take priority over no-step observations
    2. Among stepped points: sort by step DESC, then epoch DESC, then sequence DESC
    3. Among no-step points: sort by recorded_at DESC
    4. If there are conflicts at the final position, mark as ambiguous
    5. No-step observations never override stepped final points
    """
    result = FinalMetricSelection(name=name, point_count=len(points))

    if not points:
        result.selection_reason = "no points"
        return result

    # Separate stepped and no-step points
    stepped = [p for p in points if p.get("step") is not None]
    no_step = [p for p in points if p.get("step") is None]

    # Check for conflicts
    has_conflicts = any(p.get("conflict_status") == "conflicting" for p in points)
    result.has_conflicts = has_conflicts

    if stepped:
        # Sort: step DESC, epoch DESC, sequence DESC
        stepped.sort(key=lambda p: (
            p.get("step", 0) or 0,
            p.get("epoch", 0) or 0,
            p.get("sequence", 0) or 0,
        ), reverse=True)
        final = stepped[0]
        result.final_value = final.get("numeric_value")
        result.final_text = final.get("text_value")
        result.final_step = final.get("step")
        result.final_epoch = final.get("epoch")
        result.selection_reason = "highest step/epoch"
    elif no_step:
        # Sort by recorded_at DESC
        no_step.sort(key=lambda p: p.get("recorded_at", ""), reverse=True)
        final = no_step[0]
        result.final_value = final.get("numeric_value")
        result.final_text = final.get("text_value")
        result.selection_reason = "latest no-step observation"

    if has_conflicts:
        result.selection_reason += " (conflicts present)"

    return result
