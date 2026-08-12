"""Release verifier artifact selection and installed-wheel isolation tests."""

from __future__ import annotations

import json
import os
import subprocess
import venv
import zipfile
from pathlib import Path

import pytest

from scripts.verify_release import (
    VerificationFailureError,
    dependency_env,
    inspect_frontend_output,
    inspect_wheel,
    main,
    require_single_artifacts,
    sanitized_env,
)


def _write_test_wheel(
    path: Path,
    *,
    placeholder: bool = False,
    javascript_name: str = "app.a1b2c3.js",
) -> None:
    files = {
        "researchtrace/__init__.py": '__version__ = "0.1.0"\n',
        "researchtrace/api/app.py": "STATIC_ROOT = None\n",
        "researchtrace/storage/migrations/env.py": "# migration\n",
        "researchtrace/static/index.html": (
            "<p>Frontend not built</p>"
            if placeholder
            else (f'<div id="root"></div><script src="/assets/{javascript_name}"></script>')
        ),
        f"researchtrace/static/assets/{javascript_name}": "console.log('real')",
        "researchtrace/static/assets/app.a1b2c3.css": "body{}",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def _write_installable_minimal_wheel(path: Path) -> None:
    distribution = "researchtrace-0.1.0.dist-info"
    files = {
        "researchtrace/__init__.py": 'ORIGIN_MARKER = "installed-wheel"\n',
        f"{distribution}/METADATA": (
            "Metadata-Version: 2.1\nName: researchtrace\nVersion: 0.1.0\n"
        ),
        f"{distribution}/WHEEL": (
            "Wheel-Version: 1.0\n"
            "Generator: researchtrace-test\n"
            "Root-Is-Purelib: true\n"
            "Tag: py3-none-any\n"
        ),
    }
    record_rows = [[name, "", ""] for name in files]
    record_rows.append([f"{distribution}/RECORD", "", ""])
    record = "\n".join(",".join(row) for row in record_rows) + "\n"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        archive.writestr(f"{distribution}/RECORD", record)


def test_private_output_selection_ignores_stale_dist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "private-output"
    output.mkdir()
    wheel = output / "researchtrace-0.1.0-py3-none-any.whl"
    sdist = output / "researchtrace-0.1.0.tar.gz"
    original_glob = Path.glob

    def fake_glob(path: Path, pattern: str):
        if path == output and pattern == "*.whl":
            return iter([wheel])
        if path == output and pattern == "*.tar.gz":
            return iter([sdist])
        return original_glob(path, pattern)

    monkeypatch.setattr(Path, "glob", fake_glob)
    assert require_single_artifacts(output) == (wheel, sdist)


def test_wheel_contents_require_real_frontend(tmp_path: Path) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    _write_test_wheel(wheel)
    details = inspect_wheel(wheel)
    assert details["hashed_javascript"] == ["researchtrace/static/assets/app.a1b2c3.js"]
    assert details["stylesheets"] == ["researchtrace/static/assets/app.a1b2c3.css"]


def test_placeholder_wheel_fails(tmp_path: Path) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    _write_test_wheel(wheel, placeholder=True)
    with pytest.raises(VerificationFailureError, match="placeholder"):
        inspect_wheel(wheel)


def test_wheel_contents_accept_vite_base64url_hash(tmp_path: Path) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    _write_test_wheel(wheel, javascript_name="index-BD-N6RTr.js")
    details = inspect_wheel(wheel)
    assert details["hashed_javascript"] == ["researchtrace/static/assets/index-BD-N6RTr.js"]


def test_sanitized_environment_removes_source_import_controls() -> None:
    environment = sanitized_env(
        {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": "source",
            "PYTHONHOME": "home",
            "PIP_EDITABLE": "1",
            "UV_PROJECT_ENVIRONMENT": "editable",
        }
    )
    assert "PYTHONPATH" not in environment
    assert "PYTHONHOME" not in environment
    assert "PIP_EDITABLE" not in environment
    assert "UV_PROJECT_ENVIRONMENT" not in environment
    assert environment["PYTHONNOUSERSITE"] == "1"
    assert "PIP_NO_INDEX" not in environment


def test_online_dependency_environment_does_not_disable_indexes() -> None:
    environment = dependency_env(
        "online",
        base={"PATH": os.environ["PATH"], "PIP_NO_INDEX": "1", "PIP_FIND_LINKS": "old"},
    )
    assert "PIP_NO_INDEX" not in environment
    assert "PIP_FIND_LINKS" not in environment


def test_installed_wheel_verifier_does_not_create_export_archive() -> None:
    source = (Path(__file__).parents[2] / "scripts" / "verify_release.py").read_text(
        encoding="utf-8"
    )
    assert 'project / "run.zip"' not in source


def test_offline_dependency_environment_requires_wheelhouse(tmp_path: Path) -> None:
    with pytest.raises(VerificationFailureError, match="wheelhouse"):
        dependency_env("offline", wheelhouse=tmp_path / "missing")
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    environment = dependency_env("offline", wheelhouse=wheelhouse)
    assert environment["PIP_NO_INDEX"] == "1"
    assert environment["PIP_FIND_LINKS"] == str(wheelhouse.resolve())


def test_formal_frontend_output_rejects_missing_and_stale_assets(tmp_path: Path) -> None:
    static = tmp_path / "src" / "researchtrace" / "static"
    assets = static / "assets"
    assets.mkdir(parents=True)
    (static / "index.html").write_text(
        '<script src="/assets/app.a1b2c3.js"></script>'
        '<link rel="stylesheet" href="/assets/app.a1b2c3.css">',
        encoding="utf-8",
    )
    (assets / "app.a1b2c3.js").write_text(
        "const product='ResearchTrace'; const locale='中文';",
        encoding="utf-8",
    )
    (assets / "app.a1b2c3.css").write_text("body{}", encoding="utf-8")
    details = inspect_frontend_output(static)
    assert details["javascript"] == ["app.a1b2c3.js"]
    assert details["stylesheets"] == ["app.a1b2c3.css"]

    (assets / "old.deadbeef.js").write_text("old", encoding="utf-8")
    with pytest.raises(VerificationFailureError, match="stale"):
        inspect_frontend_output(static)


def test_mandatory_gate_skip_is_nonzero_and_writes_explicit_output(
    tmp_path: Path,
) -> None:
    output = tmp_path / "explicit-results.json"
    exit_code = main(["--output", str(output), "--skip-gate", "installed-wheel"])
    assert exit_code != 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["all_passed"] is False
    assert data["checks"][0]["name"] == "mandatory gate skipped: installed-wheel"


def test_fresh_venv_imports_installed_wheel_not_checkout(tmp_path: Path) -> None:
    wheel = tmp_path / "researchtrace-0.1.0-py3-none-any.whl"
    _write_installable_minimal_wheel(wheel)
    venv_root = tmp_path / "fresh-venv"
    venv.EnvBuilder(with_pip=True).create(venv_root)
    python = (
        venv_root / "Scripts" / "python.exe" if os.name == "nt" else venv_root / "bin" / "python"
    )
    outside = tmp_path / "outside-checkout"
    outside.mkdir()
    environment = sanitized_env()
    installed = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)],
        cwd=outside,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed.returncode == 0, installed.stderr
    evidence = subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            (
                "import json,researchtrace;"
                "print(json.dumps({'file':researchtrace.__file__,"
                "'marker':researchtrace.ORIGIN_MARKER}))"
            ),
        ],
        cwd=outside,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert evidence.returncode == 0, evidence.stderr
    parsed = json.loads(evidence.stdout)
    assert parsed["marker"] == "installed-wheel"
    assert Path(parsed["file"]).is_relative_to(venv_root)
    assert not Path(parsed["file"]).is_relative_to(Path.cwd() / "src")
