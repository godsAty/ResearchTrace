"""Windows distribution build root identity and portability gates."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "packaging" / "windows" / "build_windows_distribution.ps1"
WHEEL = ROOT / "dist" / "researchtrace-0.1.0-py3-none-any.whl"
SCRIPT_TEXT = SCRIPT.read_text(encoding="utf-8")


def find_powershell() -> str | None:
    """Return an available PowerShell executable without trying to run it."""
    return shutil.which("powershell") or shutil.which("pwsh")


WINDOWS_POWERSHELL = pytest.mark.skipif(
    sys.platform != "win32" or find_powershell() is None,
    reason="requires Windows PowerShell",
)


def invoke(script: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    powershell = find_powershell()
    if sys.platform != "win32" or powershell is None:
        pytest.skip("requires Windows PowerShell")
    return subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ExternalWorkRoot",
            str(cwd / "external"),
            "-ValidateProjectOnly",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def project_copy(tmp_path: Path) -> Path:
    target = tmp_path / "ResearchTrace portable copy with spaces"
    (target / "packaging" / "windows").mkdir(parents=True)
    (target / "src" / "researchtrace").mkdir(parents=True)
    (target / "dist").mkdir(parents=True)
    shutil.copy2(SCRIPT, target / "packaging" / "windows" / SCRIPT.name)
    shutil.copy2(ROOT / "pyproject.toml", target / "pyproject.toml")
    shutil.copy2(ROOT / "uv.lock", target / "uv.lock")
    shutil.copy2(WHEEL, target / "dist" / WHEEL.name)
    return target


def test_build_script_has_no_checkout_specific_root() -> None:
    assert r"D:\Projects\ResearchTraceFixture".lower() not in SCRIPT_TEXT.lower()


def test_build_script_derives_project_root_from_psscriptroot() -> None:
    assert "$PSScriptRoot '..\\..'" in SCRIPT_TEXT


@pytest.mark.parametrize(
    "required_path",
    ["pyproject.toml", "uv.lock", r"dist\researchtrace-0.1.0-py3-none-any.whl"],
)
def test_build_script_checks_required_project_inputs(required_path: str) -> None:
    assert required_path in SCRIPT_TEXT


def test_build_script_checks_audited_wheel_sha256() -> None:
    assert "481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea" in SCRIPT_TEXT
    assert "Get-FileHash -LiteralPath $WheelPath -Algorithm SHA256" in SCRIPT_TEXT


def test_build_script_uses_locked_wheelhouse_by_default() -> None:
    assert "if (-not $SkipDownloads)" in SCRIPT_TEXT
    assert "download_locked_wheelhouse.py" in SCRIPT_TEXT
    assert "--lock (Join-Path $ProjectRoot 'uv.lock')" in SCRIPT_TEXT


def test_build_script_expands_plan_array_for_windows_powershell_51() -> None:
    assert "$ParsedDownloadPlan = $PlanJson | ConvertFrom-Json" in SCRIPT_TEXT
    assert "foreach ($PlanItem in $ParsedDownloadPlan)" in SCRIPT_TEXT
    assert "$DownloadPlan += $PlanItem" in SCRIPT_TEXT


def test_build_script_does_not_use_broad_pip_download() -> None:
    assert "pip download" not in SCRIPT_TEXT.lower()


def test_embedded_import_checks_disable_bytecode_generation() -> None:
    assert SCRIPT_TEXT.count("$RuntimePython -B -I -c") == 2


def test_missing_powershell_is_an_explicit_skip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert find_powershell() is None
    with pytest.raises(pytest.skip.Exception, match="requires Windows PowerShell"):
        invoke(SCRIPT, tmp_path)


@WINDOWS_POWERSHELL
def test_current_d_drive_project_and_unrelated_cwd_are_supported(tmp_path: Path) -> None:
    result = invoke(SCRIPT, tmp_path)
    assert result.returncode == 0, result.stderr
    assert '"project_identity":true' in result.stdout


@WINDOWS_POWERSHELL
def test_copy_in_path_with_spaces_is_supported(tmp_path: Path) -> None:
    target = project_copy(tmp_path)
    result = invoke(target / "packaging" / "windows" / SCRIPT.name, tmp_path)
    assert result.returncode == 0, result.stderr


@WINDOWS_POWERSHELL
@pytest.mark.parametrize(
    "missing", ["pyproject.toml", "uv.lock", "dist/researchtrace-0.1.0-py3-none-any.whl"]
)
def test_incomplete_project_is_rejected(tmp_path: Path, missing: str) -> None:
    target = project_copy(tmp_path)
    (target / missing).unlink()
    result = invoke(target / "packaging" / "windows" / SCRIPT.name, tmp_path)
    assert result.returncode != 0
    assert "project identity check failed" in result.stderr


@WINDOWS_POWERSHELL
def test_wheel_hash_mismatch_is_rejected(tmp_path: Path) -> None:
    target = project_copy(tmp_path)
    with (target / "dist" / WHEEL.name).open("ab") as stream:
        stream.write(b"tampered")
    result = invoke(target / "packaging" / "windows" / SCRIPT.name, tmp_path)
    assert result.returncode != 0
    assert "Audited wheel hash mismatch" in result.stderr
