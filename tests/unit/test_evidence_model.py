"""Tests for the metric evidence model."""
import pytest

from researchtrace.domain.evidence import (
    MetricEvidenceDTO,
    MetricPointDTO,
    MetricSeriesDTO,
    RunMetricsDTO,
    build_run_metrics,
)


class TestMetricSeriesDTO:
    def test_empty_series(self):
        s = MetricSeriesDTO(name="loss")
        assert s.final_point is None
        assert s.final_value is None
        assert s.point_count == 0
        assert s.has_conflicts is False

    def test_single_point(self):
        s = MetricSeriesDTO(name="loss", points=[
            MetricPointDTO(step=1, numeric_value=0.5),
        ])
        assert s.final_value == 0.5
        assert s.point_count == 1

    def test_multi_step_series(self):
        s = MetricSeriesDTO(name="loss", points=[
            MetricPointDTO(step=1, numeric_value=1.0),
            MetricPointDTO(step=2, numeric_value=0.8),
            MetricPointDTO(step=3, numeric_value=0.6),
        ])
        assert s.final_value == 0.6
        assert s.point_count == 3
        assert s.has_conflicts is False

    def test_conflict_detected(self):
        s = MetricSeriesDTO(name="loss", points=[
            MetricPointDTO(step=1, numeric_value=1.0, conflict=False),
            MetricPointDTO(step=1, numeric_value=2.0, conflict=True),
        ])
        assert s.has_conflicts is True

    def test_scalar_summary(self):
        metrics = RunMetricsDTO(run_id="test", series=[
            MetricSeriesDTO(name="loss", points=[MetricPointDTO(step=3, numeric_value=0.6)]),
            MetricSeriesDTO(name="acc", points=[MetricPointDTO(step=3, numeric_value=0.9)]),
        ])
        summary = metrics.scalar_summary
        assert summary == {"loss": 0.6, "acc": 0.9}


class TestBuildRunMetrics:
    def test_basic_build(self):
        raw = [
            {"name": "loss", "numeric_value": 1.0, "step": 1, "source_type": "explicit_protocol"},
            {"name": "loss", "numeric_value": 0.8, "step": 2, "source_type": "explicit_protocol"},
            {"name": "accuracy", "numeric_value": 0.9, "step": 1, "source_type": "explicit_protocol"},
        ]
        result = build_run_metrics("run1", raw)
        assert len(result.series) == 2
        assert result.total_points == 3

        loss_series = next(s for s in result.series if s.name == "loss")
        assert loss_series.point_count == 2
        assert loss_series.final_value == 0.8

    def test_multi_evidence(self):
        raw = [
            {"name": "acc", "numeric_value": 0.93, "step": 1, "source_type": "explicit_protocol"},
            {"name": "acc", "numeric_value": 0.93, "step": 1, "source_type": "structured_json"},
        ]
        result = build_run_metrics("run1", raw)
        acc = result.series[0]
        assert acc.point_count == 2  # Both preserved as separate points
