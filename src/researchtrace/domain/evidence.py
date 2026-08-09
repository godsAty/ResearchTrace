"""Metric Evidence Model v2.

Provides typed DTOs for metric series, points, and evidence sources.
These are used by CLI, API, Compare, Reports, and Web.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class MetricEvidenceDTO:
    """A single evidence source for a metric point."""
    source_type: str
    source_reference: Optional[str] = None
    confidence: Optional[float] = None
    extractor_version: Optional[str] = None


@dataclass
class MetricPointDTO:
    """A single metric measurement with optional step/epoch."""
    step: Optional[int] = None
    epoch: Optional[int] = None
    sequence: Optional[int] = None
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    recorded_at: Optional[str] = None
    conflict: bool = False
    evidence: list[MetricEvidenceDTO] = field(default_factory=list)

    @property
    def has_conflict(self) -> bool:
        """True if multiple evidence sources report different values."""
        return self.conflict


@dataclass
class MetricSeriesDTO:
    """A time series of metric points for a single metric name."""
    name: str
    unit: Optional[str] = None
    direction: Optional[str] = None
    value_type: str = "numeric"  # "numeric" or "text"
    points: list[MetricPointDTO] = field(default_factory=list)

    @property
    def final_point(self) -> Optional[MetricPointDTO]:
        """Get the last point in the series (highest step/sequence)."""
        if not self.points:
            return None
        # Sort by step (None last), then sequence, then recorded_at
        def sort_key(p: MetricPointDTO) -> tuple:
            return (
                p.step if p.step is not None else float('inf'),
                p.sequence if p.sequence is not None else float('inf'),
                p.recorded_at or "",
            )
        return sorted(self.points, key=sort_key)[-1]

    @property
    def final_value(self) -> Optional[float]:
        """Get the final numeric value."""
        fp = self.final_point
        return fp.numeric_value if fp else None

    @property
    def point_count(self) -> int:
        return len(self.points)

    @property
    def has_conflicts(self) -> bool:
        return any(p.conflict for p in self.points)


@dataclass
class RunMetricsDTO:
    """All metric series for a single run."""
    run_id: str
    series: list[MetricSeriesDTO] = field(default_factory=list)

    @property
    def scalar_summary(self) -> dict[str, float]:
        """Get a dict of final values for all numeric series."""
        result = {}
        for s in self.series:
            if s.value_type == "numeric" and s.final_value is not None:
                result[s.name] = s.final_value
        return result

    @property
    def total_points(self) -> int:
        return sum(s.point_count for s in self.series)

    @property
    def conflict_count(self) -> int:
        return sum(1 for s in self.series if s.has_conflicts)


def build_run_metrics(
    run_id: str,
    metrics: list[dict],
) -> RunMetricsDTO:
    """Build RunMetricsDTO from database metric rows.

    Args:
        run_id: The run ID
        metrics: List of dicts with keys: name, numeric_value, text_value,
                 step, epoch, unit, direction, source_type, source_reference,
                 confidence, recorded_at
    """
    # Group by metric name
    series_map: dict[str, list[dict]] = {}
    for m in metrics:
        name = m.get("name", "unknown")
        series_map.setdefault(name, []).append(m)

    series_list = []
    for name, points_data in series_map.items():
        # Get unit and direction from first point
        unit = points_data[0].get("unit")
        direction = points_data[0].get("direction")
        value_type = "numeric" if any(p.get("numeric_value") is not None for p in points_data) else "text"

        points = []
        for i, pd in enumerate(points_data):
            evidence = [MetricEvidenceDTO(
                source_type=pd.get("source_type", "manual"),
                source_reference=pd.get("source_reference"),
                confidence=pd.get("confidence"),
            )]
            points.append(MetricPointDTO(
                step=pd.get("step"),
                epoch=pd.get("epoch"),
                sequence=i,
                numeric_value=pd.get("numeric_value"),
                text_value=pd.get("text_value"),
                recorded_at=pd.get("recorded_at"),
                evidence=evidence,
            ))

        series_list.append(MetricSeriesDTO(
            name=name,
            unit=unit,
            direction=direction,
            value_type=value_type,
            points=points,
        ))

    return RunMetricsDTO(run_id=run_id, series=series_list)
