"""Compatibility hooks loaded before unit-test module collection."""

from __future__ import annotations

import sys

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised by the Python 3.10 CI matrix
    import tomli as tomllib

sys.modules.setdefault("tomllib", tomllib)
