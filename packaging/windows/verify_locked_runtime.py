"""Compare installed runtime distributions with the exact locked wheelhouse manifest."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import re
from pathlib import Path


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    locked = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    expected = {canonical_name(row["name"]): str(row["version"]) for row in locked["packages"]}
    actual: dict[str, str] = {}
    for distribution in importlib.metadata.distributions(path=[str(args.site_packages)]):
        name = distribution.metadata.get("Name")
        if name:
            actual[canonical_name(name)] = distribution.version

    missing = sorted(set(expected) - set(actual))
    unexpected = sorted(set(actual) - set(expected))
    mismatches = [
        {"name": name, "locked": expected[name], "runtime": actual[name]}
        for name in sorted(set(expected) & set(actual))
        if expected[name] != actual[name]
    ]
    result = {
        "schema_version": 1,
        "lock_package_count": len(expected),
        "runtime_package_count": len(actual),
        "missing_locked_packages": missing,
        "unexpected_runtime_packages": unexpected,
        "version_mismatches": mismatches,
        "sdist_count": int(locked["sdist_count"]),
        "wheel_only": bool(locked["wheel_only"]),
        "lock_consistency": not missing and not unexpected and not mismatches and bool(locked["lock_consistency"]),
        "locked_packages": expected,
        "runtime_packages": actual,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["lock_consistency"] and result["wheel_only"] and result["sdist_count"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
