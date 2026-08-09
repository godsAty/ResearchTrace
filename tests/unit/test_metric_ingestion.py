"""Tests for MetricIngestionService."""
import pytest
from unittest.mock import MagicMock
from researchtrace.metrics.extractors import ExtractedMetric
from researchtrace.services.metric_ingestion import MetricIngestionService, IngestionResult


class TestMetricIngestion:
    def setup_method(self):
        self.series_repo = MagicMock()
        self.point_repo = MagicMock()
        self.evidence_repo = MagicMock()
        self.service = MetricIngestionService(
            series_repo=self.series_repo,
            point_repo=self.point_repo,
            evidence_repo=self.evidence_repo,
        )

    def test_same_value_different_source_merges(self):
        """Same position + same value + different source -> 1 Point, 2 Evidence."""
        metrics = [
            ExtractedMetric(name="loss", numeric_value=1.0, step=1, source_type="explicit_protocol"),
            ExtractedMetric(name="loss", numeric_value=1.0, step=1, source_type="inferred_log"),
        ]
        # Mock series exists
        mock_series = MagicMock()
        mock_series.id = "s1"
        mock_series.unit = None
        mock_series.direction = None
        mock_series.value_type = "numeric"
        self.series_repo.get_by_name.return_value = mock_series
        self.point_repo.get_for_series_at_position.return_value = []
        self.point_repo.get_max_sequence.return_value = None

        # Mock point creation
        mock_point = MagicMock()
        mock_point.id = "p1"
        self.point_repo.create.return_value = mock_point
        self.evidence_repo.get_for_point.return_value = []

        result = self.service.ingest("run1", metrics)
        assert result.points_created == 1
        assert result.evidence_created == 2

    def test_same_position_different_value_marks_conflict(self):
        """Same position + different value -> both preserved, conflict marked."""
        metrics = [
            ExtractedMetric(name="loss", numeric_value=1.0, step=1, source_type="explicit_protocol"),
            ExtractedMetric(name="loss", numeric_value=2.0, step=1, source_type="structured_json"),
        ]
        mock_series = MagicMock()
        mock_series.id = "s1"
        mock_series.unit = None
        mock_series.direction = None
        mock_series.value_type = "numeric"
        self.series_repo.get_by_name.return_value = mock_series
        self.point_repo.get_for_series_at_position.return_value = []
        self.point_repo.get_max_sequence.return_value = None

        mock_point1 = MagicMock()
        mock_point1.id = "p1"
        mock_point1.numeric_value = 1.0
        mock_point1.text_value = None
        mock_point1.conflict_status = "none"

        mock_point2 = MagicMock()
        mock_point2.id = "p2"

        self.point_repo.create.side_effect = [mock_point1, mock_point2]
        self.evidence_repo.get_for_point.return_value = []

        result = self.service.ingest("run1", metrics)
        assert result.points_created == 2
        assert result.conflicts_detected > 0

    def test_different_step_different_points(self):
        """Different step -> different Points."""
        metrics = [
            ExtractedMetric(name="loss", numeric_value=1.0, step=1, source_type="explicit_protocol"),
            ExtractedMetric(name="loss", numeric_value=0.5, step=2, source_type="explicit_protocol"),
        ]
        mock_series = MagicMock()
        mock_series.id = "s1"
        mock_series.unit = None
        mock_series.direction = None
        mock_series.value_type = "numeric"
        self.series_repo.get_by_name.return_value = mock_series
        self.point_repo.get_for_series_at_position.return_value = []
        self.point_repo.get_max_sequence.return_value = None

        mock_point = MagicMock()
        self.point_repo.create.return_value = mock_point
        self.evidence_repo.get_for_point.return_value = []

        result = self.service.ingest("run1", metrics)
        assert result.points_created == 2

    def test_nan_rejected(self):
        """NaN values should be rejected with a warning."""
        import math
        metrics = [
            ExtractedMetric(name="loss", numeric_value=float('nan'), step=1),
        ]
        result = self.service.ingest("run1", metrics)
        assert len(result.warnings) > 0
        assert result.points_created == 0
