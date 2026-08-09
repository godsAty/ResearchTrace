"""Remove only generated local metadata while preserving locked Wheel payload."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_protected_paths(provenance_path: Path | None) -> set[str]:
    if provenance_path is None:
        return set()
    value = json.loads(provenance_path.read_text(encoding="utf-8-sig"))
    return {
        str(row["runtime_target_path"])
        for row in value["files"]
        if not row.get("generated_metadata", False)
    }


def remove_record_rows(site_packages: Path, removed: set[str]) -> tuple[int, int]:
    records_updated = 0
    rows_removed = 0
    for record in sorted(site_packages.glob("*.dist-info/RECORD")):
        with record.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        filtered = [row for row in rows if not row or row[0].replace("\\", "/") not in removed]
        difference = len(rows) - len(filtered)
        if difference:
            with record.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream, lineterminator="\n").writerows(filtered)
            records_updated += 1
            rows_removed += difference
    return records_updated, rows_removed


def sanitize_runtime(runtime_root: Path, provenance_path: Path | None = None) -> dict[str, object]:
    runtime_root = runtime_root.resolve()
    site_packages = runtime_root / "Lib" / "site-packages"
    protected = load_protected_paths(provenance_path)
    # RECORD is the only protected Wheel member that may be updated after an
    # allowed generated-file cleanup. Every other member remains immutable.
    immutable = {path for path in protected if not path.endswith(".dist-info/RECORD")}
    before = {
        relative: sha256(site_packages.joinpath(*relative.split("/")))
        for relative in immutable
        if site_packages.joinpath(*relative.split("/")).is_file()
    }

    removed: set[str] = set()
    direct_urls = sorted(site_packages.glob("*.dist-info/direct_url.json"))
    cache_files = sorted(
        path
        for path in site_packages.rglob("*")
        if path.is_file() and (path.suffix.lower() == ".pyc" or "__pycache__" in path.parts)
    )
    for path in direct_urls + cache_files:
        relative = path.relative_to(site_packages).as_posix()
        if relative in protected:
            raise RuntimeError(f"refusing to delete locked Wheel payload: {relative}")
        path.unlink()
        removed.add(relative)

    cache_directories = sorted(
        (path for path in site_packages.rglob("__pycache__") if path.is_dir()),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for directory in cache_directories:
        if any(directory.iterdir()):
            raise RuntimeError(f"refusing to remove non-cache content: {directory}")
        directory.rmdir()

    records_updated, record_rows_removed = remove_record_rows(site_packages, removed)
    modified_protected = []
    for relative, expected in before.items():
        target = site_packages.joinpath(*relative.split("/"))
        if not target.is_file() or sha256(target) != expected:
            modified_protected.append(relative)
    if modified_protected:
        raise RuntimeError(f"sanitizer modified locked Wheel payload: {modified_protected[:5]}")

    result: dict[str, object] = {
        "schema_version": 1,
        "allowed_operations": [
            "remove-generated-direct_url.json",
            "remove-generated-__pycache__",
            "remove-generated-pyc",
            "remove-corresponding-RECORD-rows",
        ],
        "forbidden_operations": [
            "rewrite-third-party-binary",
            "rewrite-third-party-python-source",
            "rewrite-third-party-METADATA",
            "rewrite-third-party-documentation",
            "replace-upstream-paths",
        ],
        "direct_url_removed": len(direct_urls),
        "cache_files_removed": len(cache_files),
        "cache_directories_removed": len(cache_directories),
        "record_rows_removed": record_rows_removed,
        "records_updated": records_updated,
        "locked_payload_files_checked": len(before),
        "locked_payload_files_modified": len(modified_protected),
        "scope_control": not modified_protected,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime_root", type=Path)
    parser.add_argument("--provenance", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = sanitize_runtime(args.runtime_root, args.provenance)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    for key, value in result.items():
        if not isinstance(value, list):
            print(f"{key.upper()}={value}")
    return 0 if result["scope_control"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
