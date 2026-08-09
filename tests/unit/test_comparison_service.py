"""Tests for ComparisonService."""
import pytest
from unittest.mock import MagicMock
from researchtrace.services.comparison_service import ComparisonService


class TestComparisonService:
    def setup_method(self):
        self.session = MagicMock()
        self.service = ComparisonService(self.session)

    def _make_run(self, run_id: str, command: str) -> MagicMock:
        """Create a mock run with all fields needed by compare()."""
        run = MagicMock()
        run.id = run_id
        run.name = f"run-{run_id[:8]}"
        run.status = "succeeded"
        run.display_command = command
        run.duration_ms = 1000
        run.exit_code = 0
        run.started_at = None
        run.git_snapshot = None
        run.environment_snapshot = None
        run.resource_summary = None
        run.parent_run_id = None
        run.replay_of_run_id = None
        return run

    def test_compare_commands_same(self):
        """Same command should show status=same on the ComparisonResponse."""
        run1 = self._make_run("a" * 32, "python train.py")
        run2 = self._make_run("b" * 32, "python train.py")

        result = self.service.compare([run1, run2])
        assert result.command_diff.status == "same"

    def test_compare_commands_different(self):
        """Different commands should show status=changed on the ComparisonResponse."""
        run1 = self._make_run("a" * 32, "python train.py --lr 0.01")
        run2 = self._make_run("b" * 32, "python train.py --lr 0.1")

        result = self.service.compare([run1, run2])
        assert result.command_diff.status == "changed"
