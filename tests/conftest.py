"""Shared test fixtures for ResearchTrace tests."""
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def tmp_project(tmp_path):
    """Create a temporary project directory with basic structure."""
    rt_dir = tmp_path / ".researchtrace"
    rt_dir.mkdir()
    (rt_dir / "objects").mkdir()
    (rt_dir / "runs").mkdir()
    (rt_dir / "reports").mkdir()
    config = tmp_path / ".researchtrace.toml"
    config.write_text('name = "test-project"\n', encoding="utf-8")
    return tmp_path
