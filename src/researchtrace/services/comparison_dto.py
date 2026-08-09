"""Comparison DTOs for structured comparison responses.

Used by CLI, API, and future Web for consistent comparison output.
"""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


SCHEMA_VERSION = 1


class DiffItem(BaseModel):
    """A single difference item."""
    status: str  # same, changed, added, removed
    left: Optional[Any] = None
    right: Optional[Any] = None
    delta: Optional[Any] = None
    details: Optional[str] = None


class AlignedMetricPoint(BaseModel):
    """A point aligned between two runs."""
    step: Optional[int] = None
    epoch: Optional[int] = None
    left_value: Optional[float] = None
    right_value: Optional[float] = None
    delta: Optional[float] = None
    left_conflict: bool = False
    right_conflict: bool = False
    left_evidence_count: int = 0
    right_evidence_count: int = 0
    status: str = "same"  # same, changed, left_only, right_only


class FinalSelectionInfo(BaseModel):
    """Final metric selection info."""
    name: str
    final_status: str  # resolved, ambiguous, missing
    final_value: Optional[float] = None
    final_step: Optional[int] = None
    final_epoch: Optional[int] = None
    selection_reason: str = ""
    has_conflicts: bool = False


class ScalarMetricDiff(BaseModel):
    """Scalar metric comparison."""
    name: str
    key: str  # name|unit|direction|value_type
    unit: Optional[str] = None
    direction: Optional[str] = None
    left_value: Optional[float] = None
    right_value: Optional[float] = None
    delta: Optional[float] = None
    status: str  # same, changed, left_only, right_only


class MetricSeriesDiff(BaseModel):
    """Full metric series comparison."""
    name: str
    key: str
    unit: Optional[str] = None
    direction: Optional[str] = None
    left_selection: Optional[FinalSelectionInfo] = None
    right_selection: Optional[FinalSelectionInfo] = None
    aligned_points: list[AlignedMetricPoint] = Field(default_factory=list)
    left_only_points: list[dict[str, Any]] = Field(default_factory=list)
    right_only_points: list[dict[str, Any]] = Field(default_factory=list)
    has_conflicts: bool = False


class RunComparisonSummary(BaseModel):
    """Summary of a single run in a comparison."""
    id: str
    name: Optional[str] = None
    status: str
    command: Optional[str] = None
    duration_ms: Optional[int] = None
    exit_code: Optional[int] = None
    started_at: Optional[str] = None


class ComparisonResponse(BaseModel):
    """Complete comparison response."""
    schema_version: int = SCHEMA_VERSION
    runs: list[RunComparisonSummary] = Field(default_factory=list)
    command_diff: Optional[DiffItem] = None
    git_diff: Optional[DiffItem] = None
    environment_diff: Optional[DiffItem] = None
    resource_diff: Optional[DiffItem] = None
    scalar_metric_diff: list[ScalarMetricDiff] = Field(default_factory=list)
    series_diff: list[MetricSeriesDiff] = Field(default_factory=list)
    conflict_diff: list[dict[str, Any]] = Field(default_factory=list)
    file_diff: list[DiffItem] = Field(default_factory=list)
    artifact_diff: list[DiffItem] = Field(default_factory=list)
    privacy_diff: list[DiffItem] = Field(default_factory=list)
    notes_tags_diff: list[DiffItem] = Field(default_factory=list)
    lineage_diff: Optional[DiffItem] = None
    research_decision_diff: list[DiffItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
