"""Deterministic local-user-path checks for the Wheel audit tool."""

from __future__ import annotations

import base64
import getpass
import hashlib
import zipfile
from typing import TYPE_CHECKING

import pytest

from scripts.audit_wheel import audit_wheel, find_local_user_path_hits

if TYPE_CHECKING:
    from pathlib import Path


def _write_minimal_pyproject(path: Path) -> None:
    path.write_text(
        """
[project]
name = "researchtrace"
version = "0.1.0"
requires-python = ">=3.10,<3.14"
dependencies = []

[project.optional-dependencies]
dev = []
""".strip()
        + "\n",
        encoding="utf-8",
    )


def _write_auditable_wheel(path: Path, sample_text: str) -> None:
    distribution = "researchtrace-0.1.0.dist-info"
    migrations = {
        "researchtrace/storage/migrations/env.py": "# migration environment\n",
        "researchtrace/storage/migrations/script.py.mako": "migration template\n",
        "researchtrace/storage/migrations/__init__.py": "",
        "researchtrace/storage/migrations/versions/__init__.py": "",
        "researchtrace/storage/migrations/versions/001_initial.py": "# 001\n",
        "researchtrace/storage/migrations/versions/002_research_constraints.py": ("# 002\n"),
        "researchtrace/storage/migrations/versions/003_failure_memory_fields.py": ("# 003\n"),
        (
            "researchtrace/storage/migrations/versions/004_privacy_format_and_policy_fields.py"
        ): "# 004\n",
        "researchtrace/storage/migrations/versions/005_run_log_table.py": "# 005\n",
    }
    files = {
        "researchtrace/__init__.py": '__version__ = "0.1.0"\n',
        "researchtrace/sample.txt": sample_text,
        "researchtrace/static/index.html": (
            '<html lang="zh-CN"><head>'
            '<link rel="stylesheet" href="/assets/app.a1b2c3.css">'
            '</head><body><script src="/assets/app.a1b2c3.js"></script></body></html>'
        ),
        "researchtrace/static/assets/app.a1b2c3.js": (
            "实验时间线;设置;Experiment Timeline;Settings"
        ),
        "researchtrace/static/assets/app.a1b2c3.css": "body{}\n",
        f"{distribution}/METADATA": (
            "Metadata-Version: 2.1\n"
            "Name: researchtrace\n"
            "Version: 0.1.0\n"
            "Requires-Python: >=3.10,<3.14\n"
        ),
        f"{distribution}/WHEEL": (
            "Wheel-Version: 1.0\n"
            "Generator: researchtrace-test\n"
            "Root-Is-Purelib: true\n"
            "Tag: py3-none-any\n"
        ),
        f"{distribution}/entry_points.txt": (
            "[console_scripts]\nrtrace = researchtrace.cli.app:app\n"
        ),
        **migrations,
    }
    record_rows = []
    for name, content in files.items():
        data = content.encode("utf-8")
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
        hash_field = "sha256=" + digest.rstrip(b"=").decode("ascii")
        record_rows.append(f"{name},{hash_field},{len(data)}")
    record_rows.append(f"{distribution}/RECORD,,")
    files[f"{distribution}/RECORD"] = "\n".join(record_rows) + "\n"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def test_plain_words_and_source_identifiers_are_not_user_paths() -> None:
    text = """
root user runner users root_dir project_root storage_root current_user run_as_user
User settings
Root directory
root = Path.cwd()
user = get_current_user()
runner = ProcessRunner()
"""
    assert find_local_user_path_hits(text) == []


@pytest.mark.parametrize(
    "text",
    [
        r"C:\Users\ExampleUser\Desktop\ResearchTrace",
        "C:/Users/alice/AppData/Local/Temp",
        "file:///C:/Users/bob/project",
    ],
)
def test_windows_user_paths_are_detected(text: str) -> None:
    assert "windows_user_path" in find_local_user_path_hits(text)


@pytest.mark.parametrize(
    "text",
    [
        "/home/root/project",
        "/home/alice/.cache",
        "file:///home/bob/output",
    ],
)
def test_linux_user_paths_are_detected(text: str) -> None:
    assert "linux_user_path" in find_local_user_path_hits(text)


@pytest.mark.parametrize(
    "text",
    [
        "/Users/alice/project",
        "/Users/runner/Library/Caches",
        "file:///Users/bob/Desktop",
    ],
)
def test_macos_user_paths_are_detected(text: str) -> None:
    assert "macos_user_path" in find_local_user_path_hits(text)


def test_wheel_with_plain_username_words_passes(tmp_path: Path) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    pyproject = tmp_path / "pyproject.toml"
    _write_minimal_pyproject(pyproject)
    _write_auditable_wheel(wheel, "root user runner current_user project_root")

    result = audit_wheel(wheel, pyproject)

    assert result["passed"] is True
    assert result["privacy"]["local_user_path_member_hits"] == []


@pytest.mark.parametrize(
    "local_path",
    [
        r"C:\Users\alice\project",
        "/home/alice/project",
        "/Users/alice/project",
    ],
)
def test_wheel_with_local_user_path_fails(
    tmp_path: Path,
    local_path: str,
) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    pyproject = tmp_path / "pyproject.toml"
    _write_minimal_pyproject(pyproject)
    _write_auditable_wheel(wheel, local_path)

    result = audit_wheel(wheel, pyproject)

    assert result["passed"] is False
    assert result["privacy"]["local_user_path_member_hits"] == ["researchtrace/sample.txt"]


@pytest.mark.parametrize("username", ["root", "user", "runner", "ExampleUser", "alice"])
def test_auditable_wheel_result_is_independent_of_username(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    username: str,
) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    pyproject = tmp_path / "pyproject.toml"
    _write_minimal_pyproject(pyproject)
    _write_auditable_wheel(wheel, "root user runner current_user project_root")
    monkeypatch.setattr(getpass, "getuser", lambda: username)

    result = audit_wheel(wheel, pyproject)

    assert result["passed"] is True
    assert result["privacy"]["local_user_path_member_hits"] == []
