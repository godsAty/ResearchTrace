"""Tests for metric deduplication logic."""
import pytest
from researchtrace.metrics.dedup import deduplicate_metrics
from researchtrace.metrics.extractors import ExtractedMetric


class TestMetricDedup:
    """Test that metric deduplication preserves time-series data."""

    def _make_metric(self, name, value, step=None, source="explicit_protocol"):
        return ExtractedMetric(
            name=name,
            numeric_value=value,
            step=step,
            source_type=source,
        )

    def _dedup(self, metrics):
        """Call the production dedup function."""
        return deduplicate_metrics(metrics)

    def test_multi_step_preserved(self):
        """Different steps must not be collapsed."""
        metrics = [
            self._make_metric("loss", 1.0, step=1),
            self._make_metric("loss", 0.8, step=2),
            self._make_metric("loss", 0.6, step=3),
        ]
        result = self._dedup(metrics)
        assert len(result) == 3
        values = sorted([m.numeric_value for m in result])
        assert values == [0.6, 0.8, 1.0]

    def test_same_step_different_source_both_preserved(self):
        """Same name+step with different sources: both preserved (different evidence)."""
        metrics = [
            self._make_metric("accuracy", 0.93, step=1, source="inferred_log"),
            self._make_metric("accuracy", 0.93, step=1, source="explicit_protocol"),
        ]
        result = self._dedup(metrics)
        assert len(result) == 2
        sources = {m.source_type for m in result}
        assert "explicit_protocol" in sources
        assert "inferred_log" in sources

    def test_same_step_different_values_both_preserved(self):
        """Same name+step with different values: both preserved (conflict)."""
        metrics = [
            self._make_metric("acc", 0.90, step=1, source="inferred_log"),
            self._make_metric("acc", 0.93, step=1, source="explicit_protocol"),
        ]
        result = self._dedup(metrics)
        assert len(result) == 2
        values = {m.numeric_value for m in result}
        assert 0.90 in values
        assert 0.93 in values

    def test_no_step_metrics_preserved(self):
        """Metrics without step are preserved (step=None is a valid key)."""
        metrics = [
            self._make_metric("final_score", 0.95, step=None),
        ]
        result = self._dedup(metrics)
        assert len(result) == 1
        assert result[0].name == "final_score"

    def test_hundred_steps(self):
        """100 steps should all be preserved."""
        metrics = [
            self._make_metric("reward", float(i), step=i)
            for i in range(100)
        ]
        result = self._dedup(metrics)
        assert len(result) == 100

    def test_mixed_names_and_steps(self):
        """Multiple metric names with multiple steps."""
        metrics = [
            self._make_metric("loss", 1.0, step=1),
            self._make_metric("loss", 0.5, step=2),
            self._make_metric("accuracy", 0.8, step=1),
            self._make_metric("accuracy", 0.9, step=2),
        ]
        result = self._dedup(metrics)
        assert len(result) == 4

    def test_exact_duplicate_removed(self):
        """Truly identical evidence (same everything) is deduplicated."""
        metrics = [
            self._make_metric("loss", 0.5, step=1, source="explicit_protocol"),
            self._make_metric("loss", 0.5, step=1, source="explicit_protocol"),
        ]
        result = self._dedup(metrics)
        assert len(result) == 1
        assert result[0].numeric_value == 0.5
