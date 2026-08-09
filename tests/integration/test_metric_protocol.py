"""Tests for the RTRACE_METRIC protocol parsing."""
import pytest
from researchtrace.metrics.extractors import ExplicitProtocolExtractor, GenericLogExtractor
from researchtrace.domain.enums import MetricSourceType


class TestExplicitProtocolExtractor:
    def setup_method(self):
        self.extractor = ExplicitProtocolExtractor()

    def test_json_format_with_step(self):
        """JSON format with step should parse correctly."""
        line = 'RTRACE_METRIC {"name":"loss","value":1.0,"step":1}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "loss"
        assert metrics[0].numeric_value == 1.0
        assert metrics[0].step == 1

    def test_kv_format_with_step(self):
        """Key-value format should parse step as metadata."""
        line = 'RTRACE_METRIC loss=1.0 step=1'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "loss"
        assert metrics[0].numeric_value == 1.0
        assert metrics[0].step == 1

    def test_kv_format_with_epoch(self):
        """Key-value format should parse epoch as metadata."""
        line = 'RTRACE_METRIC accuracy=0.9 epoch=3 direction=max'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "accuracy"
        assert metrics[0].numeric_value == 0.9
        assert metrics[0].epoch == 3
        assert metrics[0].direction == "max"

    def test_kv_format_with_unit(self):
        """Unit should be metadata, not a metric name."""
        line = 'RTRACE_METRIC loss=0.5 step=2 unit=cross_entropy'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "loss"
        assert metrics[0].unit == "cross_entropy"
        assert metrics[0].step == 2

    def test_kv_format_with_confidence(self):
        """Confidence should be metadata."""
        line = 'RTRACE_METRIC acc=0.95 confidence=0.8'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].confidence == 0.8

    def test_json_format_with_name_value(self):
        """JSON with name/value should work."""
        line = 'RTRACE_METRIC {"name":"score","value":42.0,"step":1,"epoch":5}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "score"
        assert metrics[0].step == 1
        assert metrics[0].epoch == 5

    def test_kv_no_step_creates_none(self):
        """KV format without step should have step=None."""
        line = 'RTRACE_METRIC loss=1.0'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].step is None

    def test_json_invalid_returns_empty(self):
        """Invalid JSON should return empty."""
        metrics = self.extractor.extract_from_line('RTRACE_METRIC {not json}')
        assert len(metrics) == 0

    def test_kv_empty_returns_empty(self):
        """Empty KV should return empty."""
        metrics = self.extractor.extract_from_line('RTRACE_METRIC')
        assert len(metrics) == 0

    def test_non_rtrace_returns_empty(self):
        """Non-RTRACE_METRIC lines should return empty."""
        metrics = self.extractor.extract_from_line('loss=1.0 step=1')
        assert len(metrics) == 0

    def test_multiple_steps_different_metrics(self):
        """Same name with different steps should produce different ExtractedMetrics."""
        m1 = self.extractor.extract_from_line('RTRACE_METRIC loss=1.0 step=1')
        m2 = self.extractor.extract_from_line('RTRACE_METRIC loss=0.5 step=2')
        assert len(m1) == 1
        assert len(m2) == 1
        assert m1[0].step == 1
        assert m2[0].step == 2
        assert m1[0].name == m2[0].name == "loss"


class TestGenericLogExtractorIgnoresProtocol:
    def setup_method(self):
        self.extractor = GenericLogExtractor()

    def test_ignores_rtrace_metric_lines(self):
        """GenericLogExtractor should skip RTRACE_METRIC lines."""
        line = 'RTRACE_METRIC loss=1.0 step=1'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_still_extracts_normal_lines(self):
        """GenericLogExtractor should still extract normal key=value."""
        line = 'loss=1.0'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) >= 1
        assert metrics[0].name == "loss"
