"""Audit a ResearchTrace wheel without installing or modifying it."""

from __future__ import annotations

import argparse
import base64
import configparser
import csv
import hashlib
import io
import json
import re
import sys
import tomllib
import zipfile
from collections import Counter
from email import policy
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from typing import Any

REQUIRED_MIGRATIONS = [
    "researchtrace/storage/migrations/env.py",
    "researchtrace/storage/migrations/script.py.mako",
    "researchtrace/storage/migrations/__init__.py",
    "researchtrace/storage/migrations/versions/__init__.py",
    "researchtrace/storage/migrations/versions/001_initial.py",
    "researchtrace/storage/migrations/versions/002_research_constraints.py",
    "researchtrace/storage/migrations/versions/003_failure_memory_fields.py",
    "researchtrace/storage/migrations/versions/004_privacy_format_and_policy_fields.py",
    "researchtrace/storage/migrations/versions/005_run_log_table.py",
]
FORBIDDEN_PREFIXES = (
    "tests/",
    "docs/",
    ".github/",
    ".git/",
    ".claude/",
    ".test-results/",
    "web/src/",
    "web/node_modules/",
    ".venv/",
    "alembic/",
)
LITERAL_MARKERS = {
    "source_checkout_path": re.compile(r"D:\\Desktop", re.IGNORECASE),
    "sandbox_name": re.compile(r"CodexSandbox", re.IGNORECASE),
    "github_classic_prefix": re.compile(r"ghp_", re.IGNORECASE),
    "github_fine_grained_prefix": re.compile(r"github_pat_", re.IGNORECASE),
    "openai_key_prefix": re.compile(
        r"(?<![A-Za-z0-9])sk-",
        re.IGNORECASE,
    ),
    "openai_env_name": re.compile(r"OPENAI_API_KEY"),
    "github_env_name": re.compile(r"GITHUB_TOKEN"),
    "bearer_literal": re.compile(r"\bBearer\b", re.IGNORECASE),
    "test_results_name": re.compile(r"\.test-results", re.IGNORECASE),
    "external_verification_path": re.compile(
        r"ResearchTrace(?:WheelVerify|InstalledProject)",
        re.IGNORECASE,
    ),
}
EXPECTED_DEFENSIVE_MARKER_MEMBERS = {
    "researchtrace/security/artifact_policy.py",
    "researchtrace/security/redactor.py",
}
SECRET_SHAPES = {
    "github_classic_token": re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    "github_fine_grained_token": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    "openai_key_shape": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "bearer_token_shape": re.compile(
        r"Bearer\s+[A-Za-z0-9._~-]{20,}",
        re.IGNORECASE,
    ),
}
LOCAL_USER_PATH_PATTERNS = {
    "windows_user_path": re.compile(
        r"(?:file:///)?[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"'<>]+[\\/]",
        re.IGNORECASE,
    ),
    "linux_user_path": re.compile(
        r"(?:file://)?/home/[^/\s\"'<>]+/",
    ),
    "macos_user_path": re.compile(
        r"(?:file://)?/Users/[^/\s\"'<>]+/",
    ),
}


def _normalise_requirement(value: str) -> str:
    return re.sub(r"\s+", "", value).replace('"', "'").lower()


def _normalise_specifier_set(value: str) -> list[str]:
    return sorted(
        part.strip().replace(" ", "")
        for part in value.split(",")
        if part.strip()
    )


def _json_dump(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def find_local_user_path_hits(text: str) -> list[str]:
    """Return deterministic path-shape labels without exposing matched values."""

    return sorted(
        label
        for label, pattern in LOCAL_USER_PATH_PATTERNS.items()
        if pattern.search(text)
    )


def _metadata(
    archive: zipfile.ZipFile,
    files: list[str],
    project: dict[str, Any],
) -> tuple[str, dict[str, object]]:
    metadata_members = [name for name in files if name.endswith(".dist-info/METADATA")]
    if len(metadata_members) != 1:
        raise ValueError(f"expected one METADATA, found {len(metadata_members)}")
    dist_info = metadata_members[0].rsplit("/", 1)[0]
    required = [
        f"{dist_info}/METADATA",
        f"{dist_info}/WHEEL",
        f"{dist_info}/RECORD",
        f"{dist_info}/entry_points.txt",
    ]
    missing = [name for name in required if name not in files]
    if missing:
        return dist_info, {
            "required_members": required,
            "missing_members": missing,
            "passed": False,
        }

    metadata = BytesParser(policy=policy.compat32).parsebytes(
        archive.read(f"{dist_info}/METADATA")
    )
    wheel_metadata = BytesParser(policy=policy.compat32).parsebytes(
        archive.read(f"{dist_info}/WHEEL")
    )
    entry_parser = configparser.ConfigParser()
    entry_parser.read_string(
        archive.read(f"{dist_info}/entry_points.txt").decode("utf-8")
    )
    console_scripts = (
        dict(entry_parser.items("console_scripts"))
        if entry_parser.has_section("console_scripts")
        else {}
    )
    requires_dist = [str(item) for item in metadata.get_all("Requires-Dist") or []]
    expected_runtime = list(project.get("dependencies", []))
    expected_dev = [
        f"{item}; extra == 'dev'"
        for item in project.get("optional-dependencies", {}).get("dev", [])
    ]
    expected_requires = expected_runtime + expected_dev
    requires_match = sorted(map(_normalise_requirement, requires_dist)) == sorted(
        map(_normalise_requirement, expected_requires)
    )
    requires_python = str(metadata.get("Requires-Python"))
    requires_python_equivalent = _normalise_specifier_set(
        requires_python
    ) == _normalise_specifier_set(project["requires-python"])
    passed = (
        metadata.get("Name") == project["name"]
        and metadata.get("Version") == project["version"]
        and requires_python_equivalent
        and requires_match
        and wheel_metadata.get("Wheel-Version") == "1.0"
        and wheel_metadata.get("Root-Is-Purelib") == "true"
        and wheel_metadata.get("Tag") == "py3-none-any"
        and console_scripts.get("rtrace") == "researchtrace.cli.app:app"
    )
    return dist_info, {
        "required_members": required,
        "missing_members": missing,
        "name": metadata.get("Name"),
        "version": metadata.get("Version"),
        "requires_python": requires_python,
        "expected_requires_python": project["requires-python"],
        "requires_python_semantically_equivalent": requires_python_equivalent,
        "requires_dist": requires_dist,
        "expected_requires_dist": expected_requires,
        "requires_dist_matches_pyproject": requires_match,
        "wheel_version": wheel_metadata.get("Wheel-Version"),
        "root_is_purelib": wheel_metadata.get("Root-Is-Purelib"),
        "tag": wheel_metadata.get("Tag"),
        "console_scripts": console_scripts,
        "passed": passed,
    }


def _record(
    archive: zipfile.ZipFile,
    files: list[str],
    dist_info: str,
) -> dict[str, object]:
    record_member = f"{dist_info}/RECORD"
    if record_member not in files:
        return {"record_member": record_member, "missing": True, "passed": False}
    rows = list(
        csv.reader(io.StringIO(archive.read(record_member).decode("utf-8")))
    )
    malformed_rows = [
        index + 1 for index, row in enumerate(rows) if len(row) != 3
    ]
    record_paths = [row[0] for row in rows if len(row) == 3]
    duplicate_paths = sorted(
        path for path, count in Counter(record_paths).items() if count > 1
    )
    record_set = set(record_paths)
    file_set = set(files)
    unrecorded = sorted(file_set - record_set)
    missing_members = sorted(record_set - file_set)
    hash_errors: list[str] = []
    size_errors: list[str] = []
    for row in rows:
        if len(row) != 3:
            continue
        name, hash_field, size_field = row
        if name == record_member:
            if hash_field or size_field:
                hash_errors.append(name)
            continue
        if name not in file_set:
            continue
        data = archive.read(name)
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
        expected_hash = "sha256=" + digest.rstrip(b"=").decode("ascii")
        if hash_field != expected_hash:
            hash_errors.append(name)
        try:
            recorded_size = int(size_field)
        except ValueError:
            size_errors.append(name)
        else:
            if recorded_size != len(data):
                size_errors.append(name)
    passed = not any(
        (
            malformed_rows,
            duplicate_paths,
            unrecorded,
            missing_members,
            hash_errors,
            size_errors,
        )
    )
    return {
        "record_member": record_member,
        "row_count": len(rows),
        "malformed_rows": malformed_rows,
        "duplicate_paths": duplicate_paths,
        "unrecorded_members": unrecorded,
        "missing_members": missing_members,
        "hash_errors": hash_errors,
        "size_errors": size_errors,
        "passed": passed,
    }


def _privacy(
    archive: zipfile.ZipFile,
    files: list[str],
) -> dict[str, object]:
    literal_hits: dict[str, list[str]] = {
        key: [] for key in LITERAL_MARKERS
    }
    secret_hits: dict[str, list[str]] = {key: [] for key in SECRET_SHAPES}
    local_user_path_hits: dict[str, list[str]] = {
        key: [] for key in LOCAL_USER_PATH_PATTERNS
    }
    for name in files:
        text = archive.read(name).decode("utf-8", "ignore")
        if not text:
            continue
        for key, pattern in LITERAL_MARKERS.items():
            if pattern.search(text):
                literal_hits[key].append(name)
        for key, pattern in SECRET_SHAPES.items():
            if pattern.search(text):
                secret_hits[key].append(name)
        for key in find_local_user_path_hits(text):
            local_user_path_hits[key].append(name)
    literal_hits = {
        key: sorted(value) for key, value in literal_hits.items() if value
    }
    secret_hits = {
        key: sorted(value) for key, value in secret_hits.items() if value
    }
    local_user_path_hits = {
        key: sorted(value)
        for key, value in local_user_path_hits.items()
        if value
    }
    local_user_path_members = sorted(
        {
            member
            for members in local_user_path_hits.values()
            for member in members
        }
    )
    expected_defensive_hits: dict[str, list[str]] = {}
    unexpected_literal_hits: dict[str, list[str]] = {}
    for key, members in literal_hits.items():
        expected = sorted(
            member
            for member in members
            if member in EXPECTED_DEFENSIVE_MARKER_MEMBERS
        )
        unexpected = sorted(set(members) - set(expected))
        if expected:
            expected_defensive_hits[key] = expected
        if unexpected:
            unexpected_literal_hits[key] = unexpected
    return {
        "literal_marker_hits": literal_hits,
        "expected_defensive_marker_hits": expected_defensive_hits,
        "unexpected_literal_marker_hits": unexpected_literal_hits,
        "credential_shape_hits": secret_hits,
        "local_user_path_shape_hits": local_user_path_hits,
        "local_user_path_member_hits": local_user_path_members,
        "passed": (
            not unexpected_literal_hits
            and not secret_hits
            and not local_user_path_members
        ),
    }


def audit_wheel(wheel: Path, pyproject: Path) -> dict[str, object]:
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    with zipfile.ZipFile(wheel) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        files = [name for name in names if not name.endswith("/")]
        duplicate_members = sorted(
            name for name, count in Counter(names).items() if count > 1
        )
        unsafe_members = sorted(
            name
            for name in names
            if name.startswith(("/", "\\"))
            or ".." in PurePosixPath(name).parts
            or "\\" in name
        )
        dist_info, metadata = _metadata(archive, files, project)
        javascript = sorted(
            name
            for name in files
            if name.startswith("researchtrace/static/assets/")
            and name.endswith(".js")
        )
        stylesheets = sorted(
            name
            for name in files
            if name.startswith("researchtrace/static/assets/")
            and name.endswith(".css")
        )
        required_members = [
            "researchtrace/__init__.py",
            "researchtrace/static/index.html",
            *REQUIRED_MIGRATIONS,
        ]
        missing_required = [
            name for name in required_members if name not in files
        ]
        forbidden_members = sorted(
            name
            for name in files
            if name.lower().startswith(FORBIDDEN_PREFIXES)
            or "/__pycache__/" in name.lower()
            or name.lower().endswith((".pyc", ".pyo"))
            or "/web/src/" in name.lower()
            or "/docs/internal/history/" in name.lower()
        )
        index_member = "researchtrace/static/index.html"
        index_text = (
            archive.read(index_member).decode("utf-8", "replace")
            if index_member in files
            else ""
        )
        asset_references = sorted(
            set(
                match.lstrip("/")
                for match in re.findall(
                    r"""(?:src|href)=["'](/?assets/[^"'?#]+)""",
                    index_text,
                )
            )
        )
        referenced_members = [
            f"researchtrace/static/{reference}" for reference in asset_references
        ]
        missing_referenced_assets = sorted(
            name for name in referenced_members if name not in files
        )
        javascript_text = "\n".join(
            archive.read(name).decode("utf-8", "replace")
            for name in javascript
        )
        html_lang_zh_cn = bool(
            re.search(r"""<html[^>]+\blang=["']zh-CN["']""", index_text)
        )
        chinese_text_present = (
            "实验时间线" in javascript_text and "设置" in javascript_text
        )
        english_text_present = (
            "Experiment Timeline" in javascript_text
            and "Settings" in javascript_text
        )
        source_maps = sorted(
            name
            for name in files
            if name.startswith("researchtrace/static/assets/")
            and name.endswith(".map")
        )
        vite_svg_referenced_or_present = (
            "vite.svg" in index_text.lower()
            or any(name.lower().endswith("/vite.svg") for name in files)
        )
        obsolete_bundle_referenced_or_present = (
            "index-uF1c32wq.js" in index_text
            or any(name.endswith("/index-uF1c32wq.js") for name in files)
        )
        archive_result = {
            "member_count": len(files),
            "members": files,
            "duplicate_members": duplicate_members,
            "unsafe_members": unsafe_members,
            "passed": not duplicate_members and not unsafe_members,
        }
        contents = {
            "python_package_member_count": sum(
                name.startswith("researchtrace/") for name in files
            ),
            "static_index": "researchtrace/static/index.html" in files,
            "html_lang_zh_cn": html_lang_zh_cn,
            "asset_references": asset_references,
            "missing_referenced_assets": missing_referenced_assets,
            "javascript_assets": javascript,
            "stylesheet_assets": stylesheets,
            "chinese_text_present": chinese_text_present,
            "english_text_present": english_text_present,
            "source_maps": source_maps,
            "vite_svg_referenced_or_present": vite_svg_referenced_or_present,
            "obsolete_bundle_referenced_or_present": (
                obsolete_bundle_referenced_or_present
            ),
            "required_migrations": REQUIRED_MIGRATIONS,
            "missing_required": missing_required,
            "forbidden_members": forbidden_members,
            "passed": (
                not missing_required
                and bool(javascript)
                and bool(stylesheets)
                and html_lang_zh_cn
                and not missing_referenced_assets
                and chinese_text_present
                and english_text_present
                and not source_maps
                and not vite_svg_referenced_or_present
                and not obsolete_bundle_referenced_or_present
                and not forbidden_members
            ),
        }
        privacy = _privacy(archive, files)
        record = _record(archive, files, dist_info)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    passed = all(
        bool(section["passed"])
        for section in (archive_result, metadata, contents, privacy, record)
    )
    return {
        "schema_version": 1,
        "wheel": wheel.name,
        "size_bytes": wheel.stat().st_size,
        "sha256": digest,
        "archive": archive_result,
        "metadata": metadata,
        "contents": contents,
        "privacy": privacy,
        "record": record,
        "passed": passed,
    }


def write_evidence(result: dict[str, object], evidence_dir: Path) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    _json_dump(
        evidence_dir / "wheel-contents.json",
        {
            "schema_version": result["schema_version"],
            "wheel": result["wheel"],
            "archive": result["archive"],
            "metadata": result["metadata"],
            "contents": result["contents"],
            "passed": bool(result["archive"]["passed"])
            and bool(result["metadata"]["passed"])
            and bool(result["contents"]["passed"]),
        },
    )
    _json_dump(evidence_dir / "wheel-record-check.json", result["record"])
    _json_dump(evidence_dir / "wheel-privacy-scan.json", result["privacy"])
    (evidence_dir / "wheel-hash.txt").write_text(
        f"sha256  {result['sha256']}  {result['wheel']}\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("wheel", type=Path)
    parser.add_argument(
        "--pyproject",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "pyproject.toml",
    )
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    result = audit_wheel(args.wheel.resolve(), args.pyproject.resolve())
    if args.evidence_dir:
        write_evidence(result, args.evidence_dir.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
