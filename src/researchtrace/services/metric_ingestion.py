"""Metric Ingestion Service.

Properly merges extracted metrics into MetricSeries/MetricPoint/MetricEvidence
with correct deduplication, conflict detection, and sequence ordering.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from researchtrace.metrics.extractors import ExtractedMetric
from researchtrace.storage.repositories import (
    MetricEvidenceRepo,
    MetricPointRepository,
    MetricSeriesRepository,
)


@dataclass
class IngestionResult:
    """Result of metric ingestion."""

    series_created: int = 0
    points_created: int = 0
    evidence_created: int = 0
    conflicts_detected: int = 0
    warnings: list = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.warnings is None:
            self.warnings = []


class MetricIngestionService:
    """Ingests extracted metrics into the Evidence Model.

    Rules:
    - Same series + same position (step/epoch) + same value -> one Point, multiple Evidence
    - Same series + same position + different value -> conflict group
    - Different step/epoch -> different Point
    - No-step observations -> separate Point (don't override time-series)
    - NaN/Infinity -> rejected
    """

    def __init__(
        self,
        series_repo: MetricSeriesRepository,
        point_repo: MetricPointRepository,
        evidence_repo: MetricEvidenceRepo,
    ) -> None:
        self.series_repo = series_repo
        self.point_repo = point_repo
        self.evidence_repo = evidence_repo

    def ingest(self, run_id: str, metrics: list[ExtractedMetric]) -> IngestionResult:
        """Ingest extracted metrics into the Evidence Model.

        Rules:
        - Same series + same position + same value -> 1 Point, N Evidence
        - Same series + same position + different value -> conflict group
        - Different step/epoch -> different Points
        - Idempotent: re-ingesting same data produces same result
        """
        result = IngestionResult()

        # Group by full identity (name, unit, direction, value_type)
        series_groups: dict[tuple, list[ExtractedMetric]] = {}
        for m in metrics:
            if m.numeric_value is not None:
                if math.isnan(m.numeric_value) or math.isinf(m.numeric_value):
                    result.warnings.append(f"Rejected non-finite value for {m.name}")
                    continue
            value_type = "numeric" if m.numeric_value is not None else "text"
            key = (m.name, m.unit, m.direction, value_type)
            series_groups.setdefault(key, []).append(m)

        for (series_name, unit, direction, value_type), group in series_groups.items():
            # Get or create series by full identity
            series = self.series_repo.get_by_identity(
                run_id, series_name, unit, direction, value_type
            )
            if series is None:
                series = self.series_repo.create(
                    run_id=run_id,
                    name=series_name,
                    unit=unit,
                    direction=direction,
                    value_type=value_type,
                )
                result.series_created += 1

            # Group by position (step, epoch)
            position_groups: dict[tuple, list[ExtractedMetric]] = {}
            for m in group:
                key = (m.step, m.epoch)
                position_groups.setdefault(key, []).append(m)

            for (step, epoch), pos_metrics in position_groups.items():
                # Find existing points at this position
                existing_points = self.point_repo.get_for_series_at_position(
                    series.id, step, epoch
                )

                # Check if any existing point has the same value
                value_groups: dict[tuple, list[ExtractedMetric]] = {}
                for m in pos_metrics:
                    vkey = (m.numeric_value, m.text_value)
                    value_groups.setdefault(vkey, []).append(m)

                for (num_val, txt_val), val_metrics in value_groups.items():
                    # Look for an existing point with same value
                    existing_point = None
                    for ep in existing_points:
                        if ep.numeric_value == num_val and ep.text_value == txt_val:
                            existing_point = ep
                            break

                    if existing_point is None:
                        # No matching point — check for conflict
                        conflicting_points = [
                            ep for ep in existing_points
                            if ep.numeric_value != num_val or ep.text_value != txt_val
                        ]

                        conflict_status = "none"
                        if conflicting_points:
                            conflict_status = "conflicting"
                            result.conflicts_detected += 1
                            # Mark existing points as conflicting too
                            for cp in conflicting_points:
                                if cp.conflict_status == "none":
                                    cp.conflict_status = "conflicting"

                        # Create new point
                        existing_point = self.point_repo.create(
                            series_id=series.id,
                            step=step,
                            epoch=epoch,
                            sequence=self._next_sequence(series.id),
                            numeric_value=num_val,
                            text_value=txt_val,
                            conflict_status=conflict_status,
                        )
                        result.points_created += 1
                        # Update the local list so same-batch conflicts are detected
                        existing_points.append(existing_point)

                    # Add evidence (deduplicate by source_type + source_reference)
                    for m in val_metrics:
                        if not self._evidence_exists(existing_point.id, m.source_type, m.source_reference):
                            self.evidence_repo.create(
                                point_id=existing_point.id,
                                source_type=m.source_type,
                                source_reference=m.source_reference,
                                confidence=m.confidence,
                            )
                            result.evidence_created += 1

        return result

    def _next_sequence(self, series_id: str) -> int:
        """Get next sequence number for a series."""
        existing = self.point_repo.get_max_sequence(series_id)
        return (existing or 0) + 1

    def _evidence_exists(self, point_id: str, source_type: str, source_reference: Optional[str]) -> bool:
        """Check if evidence already exists for this point."""
        existing = self.evidence_repo.get_for_point(point_id)
        for e in existing:
            if e.source_type == source_type and e.source_reference == source_reference:
                return True
        return False
