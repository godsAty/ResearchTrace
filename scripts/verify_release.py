"""Deterministic build and installed-wheel release verification.

This script builds in a temporary staging tree. It intentionally modifies that
temporary tree and never describes the build as read-only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import venv
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from scripts.canonical_git_source import (  # noqa: E402
    CanonicalSourceError,
    export_canonical_source,
    require_formal_release_state,
    verify_wheel_python_sources,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

ROOT = SCRIPT_ROOT
PLACEHOLDER_MARKERS = (
    "frontend not built",
    "placeholder",
    "run: cd web",
)
HASHED_JS = re.compile(r"(?:^|/)[^/]+[-.][A-Za-z0-9_-]{6,}\.js$")
ASSET_REFERENCE = re.compile(r"""(?:src|href)=["'](/?assets/[^"'?#]+)""")
DEPENDENCY_MODES = ("online", "offline")


class VerificationFailureError(RuntimeError):
    """A release gate failed with a user-facing explanation."""


@dataclass
class CheckResult:
    category: str
    name: str
    passed: bool
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    detail: str = ""


@dataclass
class VerificationReport:
    source_root: str
    output_path: str
    checks: list[CheckResult] = field(default_factory=list)
    artifacts: dict[str, dict[str, str | int]] = field(default_factory=dict)
    installed_evidence: dict[str, object] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(check.passed for check in self.checks)

    def to_dict(self) -> dict[str, object]:
        categories: dict[str, dict[str, int | bool]] = {}
        for check in self.checks:
            summary = categories.setdefault(
                check.category,
                {"passed": 0, "failed": 0, "all_passed": True},
            )
            key = "passed" if check.passed else "failed"
            summary[key] = int(summary[key]) + 1
            summary["all_passed"] = bool(summary["all_passed"]) and check.passed
        return {
            "all_passed": self.passed,
            "source_root": self.source_root,
            "output_path": self.output_path,
            "categories": categories,
            "artifacts": self.artifacts,
            "installed_evidence": self.installed_evidence,
            "checks": [asdict(check) for check in self.checks],
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sanitized_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment that cannot import the source checkout."""
    environment = dict(os.environ if base is None else base)
    for name in (
        "PYTHONPATH",
        "PYTHONHOME",
        "PIP_EDITABLE",
        "SETUPTOOLS_ENABLE_FEATURES",
        "UV_PROJECT_ENVIRONMENT",
        "VIRTUAL_ENV",
    ):
        environment.pop(name, None)
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return environment


def dependency_env(
    mode: str,
    *,
    wheelhouse: Path | None = None,
    base: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return explicit online/offline Python dependency settings."""
    if mode not in DEPENDENCY_MODES:
        raise VerificationFailureError(f"Unknown dependency mode: {mode}")
    environment = sanitized_env(base)
    environment.pop("PIP_NO_INDEX", None)
    environment.pop("PIP_FIND_LINKS", None)
    if mode == "offline":
        if wheelhouse is None or not wheelhouse.is_dir():
            raise VerificationFailureError(
                "Offline dependency mode requires an existing --wheelhouse directory "
                "containing build and runtime dependencies."
            )
        environment["PIP_NO_INDEX"] = "1"
        environment["PIP_FIND_LINKS"] = str(wheelhouse.resolve())
    return environment


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: float = 300,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def require_single_wheel(output_dir: Path) -> Path:
    """Select the sole Wheel and reject archive side effects."""
    wheels = list(output_dir.glob("*.whl"))
    forbidden_archives = [
        *output_dir.glob("*.tar"),
        *output_dir.glob("*.tar.gz"),
        *output_dir.glob("*.tgz"),
        *output_dir.glob("*.zip"),
        *output_dir.glob("*.7z"),
    ]
    if len(wheels) != 1 or forbidden_archives:
        raise VerificationFailureError(
            f"Expected exactly one Wheel and no archives in {output_dir}; "
            f"found {len(wheels)} Wheel(s) and {len(forbidden_archives)} archive(s)."
        )
    return wheels[0]


def inspect_wheel(wheel: Path) -> dict[str, object]:
    """Verify required package, migration, and real frontend wheel members."""
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        required = (
            "researchtrace/__init__.py",
            "researchtrace/api/app.py",
            "researchtrace/storage/migrations/env.py",
            "researchtrace/static/index.html",
        )
        missing = [name for name in required if name not in names]
        if missing:
            raise VerificationFailureError("Wheel is missing: " + ", ".join(missing))
        index = archive.read("researchtrace/static/index.html").decode("utf-8", "replace")
        lowered = index.lower()
        marker = next((item for item in PLACEHOLDER_MARKERS if item in lowered), None)
        if marker is not None:
            raise VerificationFailureError(f"Wheel frontend is a placeholder (marker: {marker!r}).")
        javascript = [
            name
            for name in names
            if name.startswith("researchtrace/static/") and HASHED_JS.search(name)
        ]
        stylesheets = [
            name
            for name in names
            if name.startswith("researchtrace/static/") and name.endswith(".css")
        ]
        if not javascript:
            raise VerificationFailureError("Wheel contains no hashed JavaScript asset.")
        if not stylesheets:
            raise VerificationFailureError("Wheel contains no CSS asset.")
        return {
            "member_count": len(names),
            "index": "researchtrace/static/index.html",
            "hashed_javascript": javascript,
            "stylesheets": stylesheets,
        }


def _record_process(
    report: VerificationReport,
    category: str,
    name: str,
    process: subprocess.CompletedProcess[str],
) -> bool:
    passed = process.returncode == 0
    report.checks.append(
        CheckResult(
            category=category,
            name=name,
            passed=passed,
            exit_code=process.returncode,
            stdout=process.stdout,
            stderr=process.stderr,
        )
    )
    return passed


def _record_failure(
    report: VerificationReport,
    category: str,
    name: str,
    detail: str,
) -> None:
    report.checks.append(CheckResult(category=category, name=name, passed=False, detail=detail))


def _export_staging_tree(source: Path, source_commit: str, staging: Path, work_root: Path) -> None:
    """Create build input from authoritative Git object bytes, never checkout bytes."""
    require_formal_release_state(source, source_commit)
    export_canonical_source(
        source,
        source_commit,
        staging,
        manifest_path=work_root / "canonical-source-manifest.json",
    )


def _build_frontend(
    staging: Path,
    report: VerificationReport,
    environment: dict[str, str],
    dependency_mode: str,
    npm_cache: Path | None,
) -> bool:
    web = staging / "web"
    lock = web / "package-lock.json"
    if not lock.is_file():
        _record_failure(
            report,
            "frontend_checks",
            "frontend lock file",
            "web/package-lock.json is absent; deterministic npm ci cannot run.",
        )
        return False
    install = ["npm", "ci"]
    install_name = "npm ci online"
    if dependency_mode == "offline":
        if npm_cache is None or not npm_cache.is_dir():
            _record_failure(
                report,
                "frontend_checks",
                "offline npm cache preflight",
                "Offline dependency mode requires an existing --npm-cache directory.",
            )
            return False
        install.extend(["--offline", "--cache", str(npm_cache.resolve())])
        install_name = "npm ci offline"
    commands = (
        (install_name, install),
        ("npm lint", ["npm", "run", "lint"]),
        ("npm typecheck", ["npm", "run", "typecheck"]),
        ("npm test", ["npm", "test", "--", "--run"]),
        ("npm build", ["npm", "run", "build"]),
    )
    for name, command in commands:
        process = run_command(command, cwd=web, env=environment, timeout=600)
        if not _record_process(report, "frontend_checks", name, process):
            return False
    static = staging / "src" / "researchtrace" / "static"
    try:
        details = inspect_frontend_output(static)
    except VerificationFailureError as exc:
        _record_failure(
            report,
            "frontend_checks",
            "frontend output",
            str(exc),
        )
        return False
    report.checks.append(
        CheckResult(
            category="frontend_checks",
            name="formal static output",
            passed=True,
            detail=json.dumps(details, sort_keys=True),
        )
    )
    return True


def inspect_frontend_output(static: Path) -> dict[str, object]:
    """Validate Vite's single formal output tree and its referenced assets."""
    index_path = static / "index.html"
    if not index_path.is_file():
        raise VerificationFailureError(
            "src/researchtrace/static/index.html was not produced by the frontend build."
        )
    index = index_path.read_text(encoding="utf-8", errors="replace")
    references = ASSET_REFERENCE.findall(index)
    if not references:
        raise VerificationFailureError(
            "Frontend index.html references no JavaScript or CSS assets."
        )
    resolved: list[Path] = []
    for reference in references:
        relative = reference.lstrip("/")
        asset = static / relative
        if not asset.is_file():
            raise VerificationFailureError(
                f"Frontend index.html references a missing asset: {reference}"
            )
        resolved.append(asset)
    javascript = [path for path in resolved if path.suffix == ".js"]
    stylesheets = [path for path in resolved if path.suffix == ".css"]
    if not javascript or not stylesheets:
        raise VerificationFailureError("Frontend output must reference current JavaScript and CSS.")
    all_hashed = {
        path.resolve()
        for path in (static / "assets").glob("*.js")
        if HASHED_JS.search(path.as_posix())
    }
    referenced_hashed = {path.resolve() for path in javascript}
    stale = sorted(path.name for path in all_hashed - referenced_hashed)
    if stale:
        raise VerificationFailureError(
            "Frontend output contains unreferenced stale JavaScript bundles: " + ", ".join(stale)
        )
    bundle_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace") for path in javascript
    )
    if "ResearchTrace" not in bundle_text:
        raise VerificationFailureError("Current JavaScript bundle lacks the English product text.")
    if not re.search(r"[\u4e00-\u9fff]", bundle_text):
        raise VerificationFailureError("Current JavaScript bundle lacks Chinese localized text.")
    return {
        "index": str(index_path),
        "javascript": [path.name for path in javascript],
        "stylesheets": [path.name for path in stylesheets],
        "asset_references": references,
        "stale_javascript": stale,
    }


def _run_source_checks(
    report: VerificationReport,
    python: Path,
    root: Path,
    environment: dict[str, str],
) -> bool:
    source_environment = dict(environment)
    source_environment["PYTHONPATH"] = str(root / "src")
    commands = (
        (
            "compileall",
            [str(python), "-m", "compileall", "-q", "src", "tests", "scripts", "examples"],
        ),
        ("ruff format", [str(python), "-m", "ruff", "format", "--check", "."]),
        ("ruff check", [str(python), "-m", "ruff", "check", "."]),
        ("mypy", [str(python), "-m", "mypy", "src"]),
        ("pytest", [str(python), "-m", "pytest", "tests", "-q"]),
    )
    passed = True
    for name, command in commands:
        process = run_command(command, cwd=root, env=source_environment, timeout=900)
        passed = _record_process(report, "source_checks", name, process) and passed
    return passed


def _venv_paths(venv_root: Path) -> tuple[Path, Path]:
    if sys.platform == "win32":
        return venv_root / "Scripts" / "python.exe", venv_root / "Scripts" / "rtrace.exe"
    return venv_root / "bin" / "python", venv_root / "bin" / "rtrace"


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _http_get(url: str, timeout: float = 2) -> tuple[int, str, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return (
                response.status,
                response.headers.get("content-type", ""),
                response.read().decode("utf-8", "replace"),
            )
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("content-type", ""), exc.read().decode("utf-8", "replace")


def _verify_installed_wheel(
    report: VerificationReport,
    wheel: Path,
    wheel_details: dict[str, object],
    work_root: Path,
    dependency_mode: str,
    wheelhouse: Path | None,
) -> bool:
    venv_root = work_root / "installed-venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(venv_root)
    python, rtrace = _venv_paths(venv_root)
    outside_cwd = work_root / "outside-source-cwd"
    outside_cwd.mkdir()
    environment = dependency_env(dependency_mode, wheelhouse=wheelhouse)
    install = [str(python), "-m", "pip", "install"]
    if dependency_mode == "offline":
        install.append("--no-index")
        install.extend(["--find-links", str(wheelhouse)])
    install.append(str(wheel))
    process = run_command(install, cwd=outside_cwd, env=environment, timeout=600)
    if not _record_process(report, "installed_wheel_checks", "install exact wheel", process):
        return False

    evidence_code = (
        "import importlib.metadata,json,pathlib,researchtrace;"
        "from researchtrace.api.app import STATIC_ROOT;"
        "print(json.dumps({'module':researchtrace.__file__,"
        "'distribution':str(importlib.metadata.distribution('researchtrace')._path),"
        "'version':importlib.metadata.version('researchtrace'),"
        "'static':str(STATIC_ROOT),'python':str(pathlib.Path(__import__('sys').executable))}))"
    )
    evidence_process = run_command(
        [str(python), "-I", "-c", evidence_code],
        cwd=outside_cwd,
        env=environment,
    )
    if not _record_process(
        report,
        "installed_wheel_checks",
        "installed origin evidence",
        evidence_process,
    ):
        return False
    try:
        evidence = json.loads(evidence_process.stdout)
    except json.JSONDecodeError as exc:
        _record_failure(report, "security_checks", "parse origin evidence", str(exc))
        return False
    report.installed_evidence = evidence
    module_path = Path(evidence["module"]).resolve()
    static_path = Path(evidence["static"]).resolve()
    venv_resolved = venv_root.resolve()
    if not module_path.is_relative_to(venv_resolved):
        _record_failure(
            report,
            "security_checks",
            "source checkout exclusion",
            f"researchtrace.__file__ is outside the fresh venv: {module_path}",
        )
        return False
    if module_path.is_relative_to(ROOT) or static_path.is_relative_to(ROOT):
        _record_failure(
            report,
            "security_checks",
            "source checkout exclusion",
            "Installed import or static path resolves into the source checkout.",
        )
        return False
    report.checks.append(
        CheckResult(
            category="security_checks",
            name="source checkout exclusion",
            passed=True,
            detail=str(module_path),
        )
    )

    commands = (
        ("version", [str(rtrace), "version"]),
        ("help", [str(rtrace), "--help"]),
    )
    for name, command in commands:
        process = run_command(command, cwd=outside_cwd, env=environment)
        if not _record_process(report, "installed_wheel_checks", f"rtrace {name}", process):
            return False

    project = work_root / "installed-project"
    project.mkdir()
    init = run_command([str(rtrace), "init"], cwd=project, env=environment)
    if not _record_process(report, "installed_wheel_checks", "rtrace init", init):
        return False
    success = run_command(
        [str(rtrace), "run", "--", str(python), "-c", "print('installed-success')"],
        cwd=project,
        env=environment,
        timeout=120,
    )
    if not _record_process(report, "installed_wheel_checks", "wrapped success", success):
        return False
    listing = run_command([str(rtrace), "list", "--json"], cwd=project, env=environment)
    if not _record_process(report, "installed_wheel_checks", "rtrace list", listing):
        return False
    try:
        first_run = json.loads(listing.stdout)[0]["id"]
    except (json.JSONDecodeError, IndexError, KeyError, TypeError) as exc:
        _record_failure(report, "installed_wheel_checks", "parse run list", str(exc))
        return False
    smoke_commands = (
        ("show", [str(rtrace), "show", first_run, "--json"]),
        ("note", [str(rtrace), "note", "add", first_run, "installed note"]),
        ("tag", [str(rtrace), "tag", "add", first_run, "installed"]),
        ("report", [str(rtrace), "report", "weekly"]),
        ("replay", [str(rtrace), "replay", first_run, "--dry-run"]),
        ("doctor", [str(rtrace), "doctor"]),
    )
    for name, command in smoke_commands:
        process = run_command(command, cwd=project, env=environment, timeout=120)
        if not _record_process(report, "installed_wheel_checks", f"rtrace {name}", process):
            return False
    failed = run_command(
        [str(rtrace), "run", "--", str(python), "-c", "raise SystemExit(7)"],
        cwd=project,
        env=environment,
        timeout=120,
    )
    report.checks.append(
        CheckResult(
            category="installed_wheel_checks",
            name="failed experiment returns 7",
            passed=failed.returncode == 7,
            exit_code=failed.returncode,
            stdout=failed.stdout,
            stderr=failed.stderr,
        )
    )
    if failed.returncode != 7:
        return False

    port = _free_port()
    server = subprocess.Popen(
        [
            str(python),
            "-I",
            "-c",
            (
                "from pathlib import Path;"
                "import uvicorn;"
                "from researchtrace.api.app import create_app;"
                f"uvicorn.run(create_app(Path.cwd()),host='127.0.0.1',port={port})"
            ),
        ],
        cwd=str(project),
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        health_status = 0
        for _ in range(50):
            try:
                health_status, _, _ = _http_get(f"http://127.0.0.1:{port}/api/v1/health")
                break
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.1)
        javascript = wheel_details["hashed_javascript"]
        if not isinstance(javascript, list) or not javascript:
            raise VerificationFailureError("Wheel contains no hashed JavaScript asset.")
        js_member = str(javascript[0])
        asset_path = js_member.split("researchtrace/static/", 1)[1]
        deep_status, deep_type, deep_body = _http_get(
            f"http://127.0.0.1:{port}/runs/installed/deep-link"
        )
        asset_status, asset_type, asset_body = _http_get(f"http://127.0.0.1:{port}/{asset_path}")
        frontend_ok = (
            health_status == 200
            and deep_status == 200
            and "text/html" in deep_type
            and not any(marker in deep_body.lower() for marker in PLACEHOLDER_MARKERS)
            and asset_status == 200
            and "javascript" in asset_type
            and bool(asset_body)
        )
        report.checks.append(
            CheckResult(
                category="frontend_checks",
                name="packaged API, deep link, and real asset",
                passed=frontend_ok,
                detail=(
                    f"health={health_status}, deep={deep_status}/{deep_type}, "
                    f"asset={asset_status}/{asset_type}"
                ),
            )
        )
        return frontend_ok
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def verify(
    *,
    root: Path,
    python: Path,
    output_path: Path,
    wheel: Path | None,
    dependency_mode: str,
    npm_cache: Path | None,
    wheelhouse: Path | None,
    skipped_gates: list[str],
    source_commit: str | None = None,
) -> VerificationReport:
    report = VerificationReport(str(root), str(output_path))
    if skipped_gates:
        for gate in skipped_gates:
            _record_failure(
                report,
                "security_checks",
                f"mandatory gate skipped: {gate}",
                "Mandatory release gates cannot be skipped.",
            )
        return report

    if wheel is not None:
        if not wheel.is_file() or wheel.suffix != ".whl":
            _record_failure(
                report,
                "build_checks",
                "existing wheel preflight",
                f"Existing wheel does not exist or is not a .whl file: {wheel}",
            )
            return report
        dependency_env(
            dependency_mode,
            wheelhouse=wheelhouse,
        )
        try:
            wheel_details = inspect_wheel(wheel)
        except (OSError, VerificationFailureError, zipfile.BadZipFile) as exc:
            _record_failure(
                report,
                "build_checks",
                "existing wheel inspection",
                str(exc),
            )
            return report
        report.artifacts["wheel"] = {
            "filename": wheel.name,
            "sha256": sha256_file(wheel),
            "size": wheel.stat().st_size,
        }
        report.checks.append(
            CheckResult(
                category="build_checks",
                name="existing wheel contents",
                passed=True,
                detail=json.dumps(wheel_details, sort_keys=True),
            )
        )
        with tempfile.TemporaryDirectory(prefix="researchtrace-existing-wheel-") as temporary:
            _verify_installed_wheel(
                report,
                wheel,
                wheel_details,
                Path(temporary).resolve(),
                dependency_mode,
                wheelhouse,
            )
        return report

    if dependency_mode == "offline":
        if npm_cache is None or not npm_cache.is_dir():
            _record_failure(
                report,
                "frontend_checks",
                "offline npm cache preflight",
                "Offline dependency mode requires an existing --npm-cache directory.",
            )
        if wheelhouse is None or not wheelhouse.is_dir():
            _record_failure(
                report,
                "build_checks",
                "offline wheelhouse preflight",
                "Offline dependency mode requires an existing --wheelhouse directory "
                "with build and runtime dependencies.",
            )
        if not report.passed and report.checks:
            return report

    if source_commit is None:
        _record_failure(
            report,
            "security_checks",
            "canonical source commit",
            "Source-building verification requires --source-commit.",
        )
        return report

    clean_environment = dependency_env(dependency_mode, wheelhouse=wheelhouse)
    _run_source_checks(report, python, root, clean_environment)

    with tempfile.TemporaryDirectory(prefix="researchtrace-release-") as temporary:
        work_root = Path(temporary).resolve()
        staging = work_root / "staging"
        output_dir = work_root / "build-output"
        output_dir.mkdir()
        try:
            _export_staging_tree(root, source_commit, staging, work_root)
        except (CanonicalSourceError, OSError) as exc:
            _record_failure(report, "security_checks", "canonical Git source export", str(exc))
            return report
        report.checks.append(
            CheckResult(
                category="security_checks",
                name="canonical Git source export",
                passed=True,
                detail=f"commit={source_commit.lower()}",
            )
        )
        if not _build_frontend(
            staging,
            report,
            clean_environment,
            dependency_mode,
            npm_cache,
        ):
            return report

        build_process = run_command(
            [
                str(python),
                "-m",
                "build",
                "--wheel",
                "--outdir",
                str(output_dir),
                str(staging),
            ],
            cwd=work_root,
            env=clean_environment,
            timeout=600,
        )
        if not _record_process(report, "build_checks", "one isolated build", build_process):
            return report
        try:
            wheel = require_single_wheel(output_dir)
            wheel_details = inspect_wheel(wheel)
            source_artifact = verify_wheel_python_sources(root, source_commit, wheel)
        except (OSError, VerificationFailureError, zipfile.BadZipFile) as exc:
            _record_failure(report, "build_checks", "artifact inspection", str(exc))
            return report
        report.checks.append(
            CheckResult(
                category="security_checks",
                name="Git blob to Wheel source correspondence",
                passed=bool(source_artifact["passed"]),
                detail=json.dumps(source_artifact, sort_keys=True),
            )
        )
        if not source_artifact["passed"]:
            return report
        report.artifacts["wheel"] = {
            "filename": wheel.name,
            "sha256": sha256_file(wheel),
            "size": wheel.stat().st_size,
        }
        report.checks.append(
            CheckResult(
                category="build_checks",
                name="wheel contents",
                passed=True,
                detail=json.dumps(wheel_details, sort_keys=True),
            )
        )
        _verify_installed_wheel(
            report,
            wheel,
            wheel_details,
            work_root,
            dependency_mode,
            wheelhouse,
        )
    return report


def _write_report(report: VerificationReport, path: Path) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument(
        "--wheel",
        type=Path,
        help=(
            "Verify an existing wheel without building a source distribution "
            "or rebuilding frontend assets."
        ),
    )
    parser.add_argument(
        "--dependency-mode",
        choices=DEPENDENCY_MODES,
        default="online",
        help="Use normal registries (online) or explicit local caches only (offline).",
    )
    parser.add_argument(
        "--npm-cache",
        type=Path,
        help="Required npm cache directory in offline dependency mode.",
    )
    parser.add_argument(
        "--wheelhouse",
        type=Path,
        help="Offline directory containing wheels for runtime dependencies.",
    )
    parser.add_argument(
        "--source-commit",
        help="Full 40-character commit used for commit-addressed canonical source export.",
    )
    parser.add_argument(
        "--skip-gate",
        action="append",
        default=[],
        help="Recorded as a mandatory-gate failure; release gates cannot be skipped.",
    )
    arguments = parser.parse_args(argv)
    try:
        report = verify(
            root=ROOT,
            python=arguments.python.resolve(),
            output_path=arguments.output,
            wheel=arguments.wheel.resolve() if arguments.wheel else None,
            dependency_mode=arguments.dependency_mode,
            npm_cache=arguments.npm_cache.resolve() if arguments.npm_cache else None,
            wheelhouse=arguments.wheelhouse.resolve() if arguments.wheelhouse else None,
            skipped_gates=arguments.skip_gate,
            source_commit=arguments.source_commit,
        )
    except (OSError, subprocess.SubprocessError, VerificationFailureError) as exc:
        report = VerificationReport(str(ROOT), str(arguments.output))
        _record_failure(report, "security_checks", "verifier execution", str(exc))
    _write_report(report, arguments.output)
    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
