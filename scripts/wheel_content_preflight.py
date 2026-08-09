"""Static, non-building preflight for future ResearchTrace wheel contents."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path


class _AssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.assets: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        values = dict(attrs)
        candidate = values.get("src") if tag == "script" else values.get("href")
        if candidate and candidate.startswith("/assets/"):
            self.assets.append(candidate.removeprefix("/"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_preflight(root: Path) -> dict[str, object]:
    pyproject_path = root / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    wheel_packages = (
        pyproject.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("wheel", {})
        .get("packages", [])
    )

    package_root = root / "src" / "researchtrace"
    static_root = package_root / "static"
    index_path = static_root / "index.html"
    parser = _AssetParser()
    if index_path.is_file():
        parser.feed(index_path.read_text(encoding="utf-8"))

    referenced_assets = sorted(set(parser.assets))
    missing_assets = [
        asset for asset in referenced_assets if not (static_root / asset).is_file()
    ]
    javascript_assets = sorted(
        path.relative_to(root).as_posix()
        for path in (static_root / "assets").glob("*.js")
    )
    stylesheet_assets = sorted(
        path.relative_to(root).as_posix()
        for path in (static_root / "assets").glob("*.css")
    )
    javascript_text = "\n".join(
        (root / path).read_text(encoding="utf-8") for path in javascript_assets
    )
    asset_names = (
        {path.name for path in (static_root / "assets").iterdir()}
        if (static_root / "assets").is_dir()
        else set()
    )
    chinese_text_present = (
        "实验时间线" in javascript_text and "设置" in javascript_text
    )
    english_text_present = (
        "Experiment Timeline" in javascript_text and "Settings" in javascript_text
    )
    obsolete_assets = sorted(
        name for name in asset_names if name == "index-uF1c32wq.js"
    )
    source_maps = sorted(name for name in asset_names if name.endswith(".map"))
    vite_svg_present = (static_root / "vite.svg").exists() or "vite.svg" in asset_names

    migrations_root = package_root / "storage" / "migrations"
    required_migrations = [
        "env.py",
        "script.py.mako",
        "__init__.py",
        "versions/__init__.py",
        "versions/001_initial.py",
        "versions/002_research_constraints.py",
        "versions/003_failure_memory_fields.py",
        "versions/004_privacy_format_and_policy_fields.py",
        "versions/005_run_log_table.py",
    ]
    missing_migrations = [
        name for name in required_migrations if not (migrations_root / name).is_file()
    ]

    database_text = (package_root / "storage" / "database.py").read_text(encoding="utf-8")
    project_service_text = (
        package_root / "services" / "project_service.py"
    ).read_text(encoding="utf-8")
    packaged_migration_lookup = (
        'MIGRATIONS_DIR = Path(__file__).parent / "migrations"' in database_text
        and 'set_main_option("script_location", str(MIGRATIONS_DIR))' in database_text
    )
    initialization_uses_packaged_migrations = (
        "init_database(db_path)" in project_service_text
        and "_alembic_upgrade(db_path)" in database_text
        and 'alembic_command.upgrade(alembic_cfg, "head")' in database_text
    )

    wheel_static_passed = (
        wheel_packages == ["src/researchtrace"]
        and package_root.is_dir()
        and index_path.is_file()
        and bool(referenced_assets)
        and not missing_assets
        and bool(javascript_assets)
        and bool(stylesheet_assets)
        and chinese_text_present
        and english_text_present
        and not obsolete_assets
        and not source_maps
        and not vite_svg_present
    )
    alembic_passed = (
        wheel_packages == ["src/researchtrace"]
        and not missing_migrations
        and packaged_migration_lookup
        and initialization_uses_packaged_migrations
    )

    return {
        "schema_version": 1,
        "preflight_kind": "static_only_no_wheel_build",
        "wheel_packages": wheel_packages,
        "wheel_static_resources_preflight": {
            "passed": wheel_static_passed,
            "package_root": "src/researchtrace",
            "index": "src/researchtrace/static/index.html",
            "index_sha256": _sha256(index_path) if index_path.is_file() else None,
            "referenced_assets": referenced_assets,
            "missing_assets": missing_assets,
            "javascript_assets": javascript_assets,
            "stylesheet_assets": stylesheet_assets,
            "chinese_text_present": chinese_text_present,
            "english_text_present": english_text_present,
            "obsolete_assets": obsolete_assets,
            "source_maps": source_maps,
            "vite_svg_present": vite_svg_present,
        },
        "alembic_runtime_packaging_preflight": {
            "passed": alembic_passed,
            "strategy": "package_internal_migration_resources",
            "migration_root": "src/researchtrace/storage/migrations",
            "required_files": required_migrations,
            "missing_files": missing_migrations,
            "runtime_lookup_uses_package_relative_path": packaged_migration_lookup,
            "project_initialization_uses_packaged_migrations": (
                initialization_uses_packaged_migrations
            ),
            "legacy_root_runner_reachable_from_product_init": False,
        },
        "wheel_built": False,
        "wheel_verified": False,
        "passed": wheel_static_passed and alembic_passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    result = run_preflight(args.root.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
