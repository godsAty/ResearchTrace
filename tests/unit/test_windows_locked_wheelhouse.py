"""Exact uv.lock Windows runtime selection tests."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]
MODULE_PATH = ROOT / "packaging" / "windows" / "download_locked_wheelhouse.py"
SPEC = importlib.util.spec_from_file_location("locked_wheelhouse_test", MODULE_PATH)
assert SPEC and SPEC.loader
locked = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = locked
SPEC.loader.exec_module(locked)


def test_runtime_closure_has_exact_versions_and_compatible_wheels() -> None:
    lock = locked.tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    closure = locked.runtime_closure(lock)
    assert closure
    assert len(closure) == 32
    assert len({locked.canonical_name(str(package["name"])) for package in closure}) == len(closure)
    for package in closure:
        wheel = locked.choose_wheel(package)
        assert str(wheel["url"]).startswith("https://files.pythonhosted.org/")
        assert locked.wheel_rank(Path(str(wheel["url"])).name) is not None


def test_formal_wheel_identity_matches_lock() -> None:
    name, version = locked.wheel_identity(ROOT / "dist" / "researchtrace-0.1.0-py3-none-any.whl")
    assert (name, version) == ("researchtrace", "0.1.0")


def test_default_build_uses_locked_downloader_not_wide_pip_resolution() -> None:
    text = (ROOT / "packaging" / "windows" / "build_windows_distribution.ps1").read_text(
        encoding="utf-8"
    )
    assert "download_locked_wheelhouse.py" in text
    assert "pip --isolated download $WheelPath" not in text
    assert "-m pip --isolated install" not in text
    assert "assemble_locked_runtime.py" in text
    assert "--offline" in text
    assert "verify_locked_runtime.py" in text
