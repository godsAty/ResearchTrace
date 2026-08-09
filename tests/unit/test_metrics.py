"""Tests for metric extraction."""
import json
import tempfile
from pathlib import Path

import pytest

from researchtrace.metrics.extractors import (
    ExplicitProtocolExtractor,
    GenericLogExtractor,
    JsonArtifactExtractor,
    CsvArtifactExtractor,
    ExtractedMetric,
)
from researchtrace.domain.enums import MetricSourceType


class TestExtractedMetric:
    def test_default_values(self):
        metric = ExtractedMetric(name="test")
        assert metric.numeric_value is None
        assert metric.text_value is None
        assert metric.step is None
        assert metric.epoch is None
        assert metric.unit is None
        assert metric.direction is None
        assert metric.source_type == MetricSourceType.MANUAL.value
        assert metric.confidence == 1.0

    def test_with_all_fields(self):
        metric = ExtractedMetric(
            name="accuracy",
            numeric_value=0.95,
            step=10,
            epoch=5,
            unit="ratio",
            direction="maximize",
            source_type=MetricSourceType.EXPLICIT_PROTOCOL.value,
            confidence=1.0,
        )
        assert metric.name == "accuracy"
        assert metric.numeric_value == 0.95


class TestExplicitProtocolExtractor:
    def setup_method(self):
        self.extractor = ExplicitProtocolExtractor()

    def test_basic_metric(self):
        line = 'RTRACE_METRIC {"name":"accuracy","value":0.93,"step":1}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "accuracy"
        assert metrics[0].numeric_value == 0.93
        assert metrics[0].step == 1
        assert metrics[0].source_type == MetricSourceType.EXPLICIT_PROTOCOL.value
        assert metrics[0].confidence == 1.0

    def test_with_unit(self):
        line = 'RTRACE_METRIC {"name":"loss","value":0.231,"step":1,"unit":"cross_entropy"}'
        metrics = self.extractor.extract_from_line(line)
        assert metrics[0].unit == "cross_entropy"

    def test_mixed_line(self):
        line = 'Epoch 1/10: loss=0.5 RTRACE_METRIC {"name":"loss","value":0.5,"step":1}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].name == "loss"

    def test_invalid_json(self):
        line = 'RTRACE_METRIC {not valid json}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_missing_name(self):
        line = 'RTRACE_METRIC {"value":0.93}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_no_match(self):
        line = "Just a normal log line"
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_text_value(self):
        line = 'RTRACE_METRIC {"name":"status","text":"converged"}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        assert metrics[0].text_value == "converged"

    def test_with_epoch(self):
        line = 'RTRACE_METRIC {"name":"loss","value":0.5,"epoch":3}'
        metrics = self.extractor.extract_from_line(line)
        assert metrics[0].epoch == 3

    def test_with_direction(self):
        line = 'RTRACE_METRIC {"name":"accuracy","value":0.95,"direction":"maximize"}'
        metrics = self.extractor.extract_from_line(line)
        assert metrics[0].direction == "maximize"

    def test_non_numeric_value_becomes_text(self):
        line = 'RTRACE_METRIC {"name":"status","value":"done"}'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 1
        # "done" is not numeric, so numeric_value becomes None, text_value is set
        assert metrics[0].text_value == "done"

    def test_non_dict_json(self):
        line = 'RTRACE_METRIC "just a string"'
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_extract_from_file_returns_empty(self, tmp_path):
        # ExplicitProtocolExtractor inherits default extract_from_file which returns []
        path = tmp_path / "test.log"
        path.write_text('RTRACE_METRIC {"name":"acc","value":0.9}', encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0


class TestGenericLogExtractor:
    def setup_method(self):
        self.extractor = GenericLogExtractor()

    def test_key_equals_value(self):
        line = "loss=0.231"
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) >= 1
        loss = next((m for m in metrics if m.name == "loss"), None)
        assert loss is not None
        assert loss.numeric_value == 0.231
        assert loss.source_type == MetricSourceType.INFERRED_LOG.value
        assert loss.confidence == 0.6

    def test_key_colon_value(self):
        line = "accuracy: 0.934"
        metrics = self.extractor.extract_from_line(line)
        acc = next((m for m in metrics if m.name == "accuracy"), None)
        assert acc is not None
        assert acc.numeric_value == 0.934

    def test_underscore_name(self):
        line = "val_f1 = 0.881"
        metrics = self.extractor.extract_from_line(line)
        f1 = next((m for m in metrics if m.name == "val_f1"), None)
        assert f1 is not None

    def test_no_match_on_timestamp(self):
        line = "2024-01-15 12:30:45 INFO Starting..."
        metrics = self.extractor.extract_from_line(line)
        for m in metrics:
            assert not m.name.startswith("2024")

    def test_negative_value(self):
        line = "objective=-123.45"
        metrics = self.extractor.extract_from_line(line)
        obj = next((m for m in metrics if m.name == "objective"), None)
        assert obj is not None
        assert obj.numeric_value == -123.45

    def test_scientific_notation(self):
        line = "learning_rate=1e-4"
        metrics = self.extractor.extract_from_line(line)
        lr = next((m for m in metrics if m.name == "learning_rate"), None)
        assert lr is not None
        assert lr.numeric_value == pytest.approx(1e-4)

    def test_multiple_metrics_in_line(self):
        line = "loss=0.5 accuracy=0.95"
        metrics = self.extractor.extract_from_line(line)
        names = {m.name for m in metrics}
        assert "loss" in names
        assert "accuracy" in names

    def test_dotted_name(self):
        line = "train.loss=0.42"
        metrics = self.extractor.extract_from_line(line)
        loss = next((m for m in metrics if m.name == "train.loss"), None)
        assert loss is not None

    def test_no_metrics_line(self):
        line = "Starting training run..."
        metrics = self.extractor.extract_from_line(line)
        assert len(metrics) == 0

    def test_integer_value(self):
        line = "epoch=5"
        metrics = self.extractor.extract_from_line(line)
        e = next((m for m in metrics if m.name == "epoch"), None)
        assert e is not None
        assert e.numeric_value == 5.0

    def test_extract_from_file_returns_empty(self, tmp_path):
        # GenericLogExtractor inherits default extract_from_file which returns []
        path = tmp_path / "test.log"
        path.write_text("loss=0.5", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0


class TestJsonArtifactExtractor:
    def setup_method(self):
        self.extractor = JsonArtifactExtractor()

    def test_extract_from_dict(self, tmp_path):
        data = {"accuracy": 0.95, "loss": 0.1, "config": {"lr": 0.001}}
        path = tmp_path / "results.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "accuracy" in names
        assert "loss" in names
        assert "config.lr" in names

    def test_skip_large_file(self, tmp_path):
        path = tmp_path / "large.json"
        path.write_bytes(b"x" * (self.extractor.max_bytes + 1))
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_skip_non_dict(self, tmp_path):
        path = tmp_path / "list.json"
        path.write_text('[1, 2, 3]', encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_source_type(self, tmp_path):
        data = {"f1": 0.88}
        path = tmp_path / "metrics.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert metrics[0].source_type == MetricSourceType.STRUCTURED_JSON.value
        assert metrics[0].confidence == 0.9

    def test_skips_boolean_values(self, tmp_path):
        data = {"flag": True, "score": 0.5}
        path = tmp_path / "data.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "flag" not in names
        assert "score" in names

    def test_skips_string_values(self, tmp_path):
        data = {"name": "experiment", "score": 0.9}
        path = tmp_path / "data.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "name" not in names
        assert "score" in names

    def test_nested_dict_extraction(self, tmp_path):
        data = {"level1": {"level2": {"level3": {"metric": 42.0}}}}
        path = tmp_path / "nested.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "level1.level2.level3.metric" in names

    def test_max_depth_respected(self, tmp_path):
        # Default max_depth is 4, so depth 5 should be skipped
        deep_extractor = JsonArtifactExtractor(max_depth=2)
        data = {"a": {"b": {"c": {"d": 1.0}}}}
        path = tmp_path / "deep.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = deep_extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "a.b.c" not in names  # depth 3 exceeds max_depth 2

    def test_invalid_json(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("not json at all", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_integer_values_extracted(self, tmp_path):
        data = {"count": 100, "rate": 0.5}
        path = tmp_path / "ints.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        count = next((m for m in metrics if m.name == "count"), None)
        assert count is not None
        assert count.numeric_value == 100.0

    def test_empty_dict(self, tmp_path):
        path = tmp_path / "empty.json"
        path.write_text("{}", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_line_extraction_returns_empty(self):
        assert self.extractor.extract_from_line("anything") == []


class TestCsvArtifactExtractor:
    def setup_method(self):
        self.extractor = CsvArtifactExtractor()

    def test_single_row_csv(self, tmp_path):
        path = tmp_path / "results.csv"
        path.write_text("accuracy,loss,f1\n0.95,0.1,0.93\n", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "accuracy" in names
        assert "loss" in names

    def test_multi_row_skips(self, tmp_path):
        content = "x,y\n1,2\n3,4\n5,6\n"
        path = tmp_path / "data.csv"
        path.write_text(content, encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        # Multi-row CSVs should not extract as metrics by default
        assert len(metrics) == 0

    def test_source_type(self, tmp_path):
        path = tmp_path / "res.csv"
        path.write_text("score\n0.95\n", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert metrics[0].source_type == MetricSourceType.STRUCTURED_CSV.value
        assert metrics[0].confidence == 0.9

    def test_skips_large_file(self, tmp_path):
        path = tmp_path / "large.csv"
        path.write_bytes(b"x" * (self.extractor.max_bytes + 1))
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_skip_non_numeric_fields(self, tmp_path):
        path = tmp_path / "mixed.csv"
        path.write_text("name,score\nexperiment,0.95\n", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        names = {m.name for m in metrics}
        assert "name" not in names
        assert "score" in names

    def test_empty_csv(self, tmp_path):
        path = tmp_path / "empty.csv"
        path.write_text("", encoding="utf-8")
        metrics = self.extractor.extract_from_file(path)
        assert len(metrics) == 0

    def test_line_extraction_returns_empty(self):
        assert self.extractor.extract_from_line("anything") == []
