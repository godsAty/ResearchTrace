"""Tests for FinalMetricSelectionService."""
import pytest
from researchtrace.services.metric_selection import select_final_point, FinalMetricSelection


class TestSelectFinalPoint:
    def test_empty_points(self):
        result = select_final_point([], "loss")
        assert result.final_value is None
        assert result.point_count == 0
        assert "no points" in result.selection_reason

    def test_single_stepped_point(self):
        points = [{"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"}]
        result = select_final_point(points, "loss")
        assert result.final_value == 1.0
        assert result.final_step == 1
        assert "highest step" in result.selection_reason

    def test_multiple_stepped_selects_highest(self):
        points = [
            {"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": 2, "epoch": None, "sequence": 1, "numeric_value": 0.5, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
            {"step": 3, "epoch": None, "sequence": 2, "numeric_value": 0.3, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-03"},
        ]
        result = select_final_point(points, "loss")
        assert result.final_value == 0.3
        assert result.final_step == 3

    def test_no_step_does_not_override_stepped(self):
        """No-step observation should not override time-series final."""
        points = [
            {"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": 2, "epoch": None, "sequence": 1, "numeric_value": 0.5, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
            {"step": None, "epoch": None, "sequence": None, "numeric_value": 99.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-03"},
        ]
        result = select_final_point(points, "loss")
        assert result.final_value == 0.5
        assert result.final_step == 2
        assert "no-step" not in result.selection_reason.lower()

    def test_only_no_step_returns_latest(self):
        points = [
            {"step": None, "epoch": None, "sequence": None, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": None, "epoch": None, "sequence": None, "numeric_value": 2.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
        ]
        result = select_final_point(points, "score")
        assert result.final_value == 2.0
        assert "no-step" in result.selection_reason

    def test_conflict_detected(self):
        points = [
            {"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "conflicting", "recorded_at": "2024-01-01"},
        ]
        result = select_final_point(points, "loss")
        assert result.has_conflicts is True
        assert "conflicts" in result.selection_reason

    def test_step_with_epoch(self):
        points = [
            {"step": 1, "epoch": 1, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": 1, "epoch": 2, "sequence": 1, "numeric_value": 0.8, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
        ]
        result = select_final_point(points, "loss")
        assert result.final_value == 0.8
        assert result.final_epoch == 2

    def test_point_count_set(self):
        points = [
            {"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": 2, "epoch": None, "sequence": 1, "numeric_value": 0.5, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
        ]
        result = select_final_point(points, "loss")
        assert result.point_count == 2

    def test_name_preserved(self):
        result = select_final_point([], "accuracy")
        assert result.name == "accuracy"

    def test_text_value_preserved(self):
        points = [{"step": 1, "epoch": None, "sequence": 0, "numeric_value": None, "text_value": "good", "conflict_status": "none", "recorded_at": "2024-01-01"}]
        result = select_final_point(points, "status")
        assert result.final_text == "good"
        assert result.final_value is None

    def test_no_conflicts_when_clean(self):
        points = [
            {"step": 1, "epoch": None, "sequence": 0, "numeric_value": 1.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
        ]
        result = select_final_point(points, "loss")
        assert result.has_conflicts is False

    def test_same_step_different_sequence(self):
        points = [
            {"step": 5, "epoch": None, "sequence": 0, "numeric_value": 10.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-01"},
            {"step": 5, "epoch": None, "sequence": 1, "numeric_value": 20.0, "text_value": None, "conflict_status": "none", "recorded_at": "2024-01-02"},
        ]
        result = select_final_point(points, "metric")
        assert result.final_value == 20.0
        assert result.final_step == 5

    def test_final_metric_selection_dataclass(self):
        sel = FinalMetricSelection(name="test")
        assert sel.name == "test"
        assert sel.final_value is None
        assert sel.final_text is None
        assert sel.final_step is None
        assert sel.final_epoch is None
        assert sel.point_count == 0
        assert sel.has_conflicts is False
        assert sel.selection_reason == ""
