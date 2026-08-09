from __future__ import annotations

from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised by the Python 3.10 CI matrix
    import tomli as tomllib
import yaml

ROOT = Path(__file__).resolve().parents[2]
CI_PATH = ROOT / ".github" / "workflows" / "ci.yml"
QUALITY_PATH = ROOT / ".github" / "workflows" / "quality.yml"
RELEASE_PATH = ROOT / ".github" / "workflows" / "release.yml"


def _workflow(path: Path) -> dict[object, object]:
    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)
    assert isinstance(parsed.get("jobs"), dict)
    return parsed


def _run_text(job: dict[str, object]) -> str:
    steps = job.get("steps")
    assert isinstance(steps, list)
    return "\n".join(str(step.get("run", "")) for step in steps if isinstance(step, dict))


def test_workflow_yaml_files_parse() -> None:
    assert CI_PATH.is_file()
    for path in (CI_PATH, QUALITY_PATH, RELEASE_PATH):
        _workflow(path)


def test_timeout_commands_have_locked_dev_dependency() -> None:
    workflow_text = "\n".join(
        path.read_text(encoding="utf-8") for path in (CI_PATH, QUALITY_PATH, RELEASE_PATH)
    )
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime_dependencies = pyproject["project"]["dependencies"]
    dev_dependencies = [
        *pyproject["project"]["optional-dependencies"]["dev"],
        *pyproject["dependency-groups"]["dev"],
    ]

    assert "--timeout=" in workflow_text
    assert "pytest-timeout==2.4.0" in dev_dependencies
    assert not any(str(item).startswith("pytest-timeout") for item in runtime_dependencies)

    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "pytest-timeout"' in lock
    assert 'version = "2.4.0"' in lock


def test_installed_wheel_job_is_cross_platform_and_isolated() -> None:
    workflow = _workflow(CI_PATH)
    job = workflow["jobs"]["installed-wheel"]
    assert isinstance(job, dict)
    assert job["strategy"]["matrix"]["os"] == [
        "ubuntu-latest",
        "macos-latest",
        "windows-latest",
    ]
    run_text = _run_text(job)

    assert 'Path("dist").glob("*.whl")' in run_text
    assert "len(wheels) == 1" in run_text
    assert '"Scripts" if sys.platform == "win32" else "bin"' in run_text
    assert '"python.exe" if sys.platform == "win32" else "python"' in run_text
    assert '"rtrace.exe" if sys.platform == "win32" else "rtrace"' in run_text
    assert '"-m", "pip", "check"' in run_text
    assert '"-I", "-c", import_check' in run_text
    assert "GITHUB_WORKSPACE" in run_text
    assert "PYTHONPATH" not in run_text
    assert "/tmp/test-venv" not in run_text
    assert "/bin/python" not in run_text
    assert "/bin/rtrace" not in run_text


def test_release_workflow_contract_remains_release_gated() -> None:
    release = _workflow(RELEASE_PATH)
    release_job = release["jobs"]["release"]
    assert isinstance(release_job, dict)
    run_text = _run_text(release_job)
    uses = [step.get("uses") for step in release_job["steps"] if isinstance(step, dict)]

    assert "uv build" in run_text
    assert "softprops/action-gh-release@v1" in uses
    assert release_job["permissions"] == {"contents": "write"}
