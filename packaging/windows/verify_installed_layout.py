"""Verify an external installed tree against the audited installer manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("installed", type=Path)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    expected = {item["destination"]: item for item in manifest["files"]}
    actual_files = [path for path in args.installed.rglob("*") if path.is_file()]
    actual = {path.relative_to(args.installed).as_posix(): path for path in actual_files}
    missing = sorted(set(expected) - set(actual))
    mismatches: list[str] = []
    for relative, item in expected.items():
        path = actual.get(relative)
        if path is None:
            continue
        if path.stat().st_size != item["size"] or sha256(path) != item["sha256"]:
            mismatches.append(relative)
    allowed_uninstaller = {name for name in actual if name.lower().startswith("unins000.")}
    generated_python_cache = {
        name
        for name in actual
        if name.lower().endswith(".pyc") or "__pycache__" in Path(name).parts
    }
    unexpected = sorted(
        set(actual) - set(expected) - allowed_uninstaller - generated_python_cache
    )
    result = {
        "schema_version": 1,
        "expected_input_files": len(expected),
        "installed_files": len(actual),
        "allowed_uninstaller_files": len(allowed_uninstaller),
        "runtime_generated_python_cache_files": len(generated_python_cache),
        "missing_files": len(missing),
        "hash_or_size_mismatches": len(mismatches),
        "unexpected_files": len(unexpected),
        "passed": not missing and not mismatches and not unexpected,
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
