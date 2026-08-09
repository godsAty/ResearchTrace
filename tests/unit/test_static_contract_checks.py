"""Regression tests for source-level static contract checks."""

from pathlib import Path

import pytest

from scripts.static_contract_checks import find_silent_broad_excepts


def write_source(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "sample.py"
    path.write_text(source, encoding="utf-8")
    return path


def test_broad_exception_with_only_pass_is_reported(tmp_path: Path) -> None:
    path = write_source(tmp_path, "try:\n    work()\nexcept Exception:\n    pass\n")
    assert find_silent_broad_excepts(path) == [(3, "Exception")]


def test_broad_exception_that_logs_and_raises_is_allowed(tmp_path: Path) -> None:
    path = write_source(
        tmp_path,
        "try:\n    work()\nexcept Exception:\n    logger.error('failed')\n    raise\n",
    )
    assert find_silent_broad_excepts(path) == []


def test_later_pass_in_another_function_is_not_misattributed(tmp_path: Path) -> None:
    path = write_source(
        tmp_path,
        "try:\n    work()\nexcept Exception:\n    recover()\n\ndef marker():\n    pass\n",
    )
    assert find_silent_broad_excepts(path) == []


def test_syntax_error_is_explicit(tmp_path: Path) -> None:
    path = write_source(tmp_path, "def broken(:\n    pass\n")
    with pytest.raises(ValueError, match="Python syntax error"):
        find_silent_broad_excepts(path)
