"""Tests for the non-building wheel content preflight."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_preflight_module():
    script = Path(__file__).parents[2] / "scripts" / "wheel_content_preflight.py"
    spec = importlib.util.spec_from_file_location("wheel_content_preflight", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wheel_content_preflight_covers_static_and_migrations() -> None:
    root = Path(__file__).parents[2]
    result = _load_preflight_module().run_preflight(root)

    assert result["preflight_kind"] == "static_only_no_wheel_build"
    assert result["wheel_static_resources_preflight"]["passed"] is True
    assert result["alembic_runtime_packaging_preflight"]["passed"] is True
    assert result["wheel_built"] is False
    assert result["wheel_verified"] is False
    assert result["passed"] is True
