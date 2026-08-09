"""Validate every installed distribution RECORD without ignoring missing files."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

HASH_VALUE = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")


def resolve_record_path(site_packages: Path, value: str) -> Path:
    if not value or "\\" in value:
        raise ValueError("RECORD paths must be non-empty POSIX paths")
    relative = PurePosixPath(value)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise ValueError(f"unsafe RECORD path: {value!r}")
    root = site_packages.resolve()
    target = root.joinpath(*relative.parts).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"RECORD path escapes site-packages: {value!r}")
    return target


def file_digest(path: Path, algorithm: str) -> bytes:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.digest()


def verify_records(site_packages: Path) -> dict[str, object]:
    site_packages = site_packages.resolve()
    distributions = sorted(site_packages.glob("*.dist-info"))
    details: list[dict[str, object]] = []
    missing: list[dict[str, str]] = []
    hash_mismatches: list[dict[str, str]] = []
    size_mismatches: list[dict[str, object]] = []
    parse_errors: list[dict[str, object]] = []
    rows_total = 0
    record_files = 0

    for dist_info in distributions:
        record = dist_info / "RECORD"
        distribution = dist_info.name
        row_count = 0
        if not record.is_file():
            missing.append({"distribution": distribution, "path": f"{distribution}/RECORD"})
            details.append({"distribution": distribution, "record_present": False, "row_count": 0})
            continue
        record_files += 1
        seen: set[str] = set()
        try:
            with record.open("r", encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
        except (OSError, UnicodeError, csv.Error) as error:
            parse_errors.append({"distribution": distribution, "row": None, "error": str(error)})
            details.append({"distribution": distribution, "record_present": True, "row_count": 0})
            continue
        for line_number, row in enumerate(rows, 1):
            rows_total += 1
            row_count += 1
            if len(row) != 3:
                parse_errors.append(
                    {
                        "distribution": distribution,
                        "row": line_number,
                        "error": f"expected 3 columns, found {len(row)}",
                    }
                )
                continue
            value, hash_value, size_value = row
            if value in seen:
                parse_errors.append(
                    {
                        "distribution": distribution,
                        "row": line_number,
                        "error": f"duplicate path: {value}",
                    }
                )
                continue
            seen.add(value)
            try:
                target = resolve_record_path(site_packages, value)
            except ValueError as error:
                parse_errors.append(
                    {"distribution": distribution, "row": line_number, "error": str(error)}
                )
                continue
            if not target.is_file():
                missing.append({"distribution": distribution, "path": value})
                continue
            if hash_value:
                try:
                    algorithm, encoded = hash_value.split("=", 1)
                    if not algorithm or not encoded or not HASH_VALUE.fullmatch(encoded):
                        raise ValueError("invalid hash syntax")
                    expected = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
                    actual = file_digest(target, algorithm)
                except (ValueError, TypeError) as error:
                    parse_errors.append(
                        {
                            "distribution": distribution,
                            "row": line_number,
                            "error": f"invalid hash: {error}",
                        }
                    )
                else:
                    if actual != expected:
                        hash_mismatches.append(
                            {"distribution": distribution, "path": value, "algorithm": algorithm}
                        )
            if size_value:
                try:
                    expected_size = int(size_value)
                    if expected_size < 0:
                        raise ValueError("negative size")
                except ValueError as error:
                    parse_errors.append(
                        {
                            "distribution": distribution,
                            "row": line_number,
                            "error": f"invalid size: {error}",
                        }
                    )
                else:
                    actual_size = target.stat().st_size
                    if actual_size != expected_size:
                        size_mismatches.append(
                            {
                                "distribution": distribution,
                                "path": value,
                                "expected": expected_size,
                                "actual": actual_size,
                            }
                        )
        details.append(
            {"distribution": distribution, "record_present": True, "row_count": row_count}
        )

    result: dict[str, object] = {
        "schema_version": 1,
        "distribution_count": len(distributions),
        "record_file_count": record_files,
        "record_rows_total": rows_total,
        "missing_record_targets": len(missing),
        "record_hash_mismatches": len(hash_mismatches),
        "record_size_mismatches": len(size_mismatches),
        "record_parse_errors": len(parse_errors),
        "record_integrity": (
            len(distributions) == record_files
            and not missing
            and not hash_mismatches
            and not size_mismatches
            and not parse_errors
        ),
        "distributions": details,
        "missing": missing,
        "hash_mismatches": hash_mismatches,
        "size_mismatches": size_mismatches,
        "parse_errors": parse_errors,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--details-output", type=Path)
    args = parser.parse_args()
    result = verify_records(args.site_packages)
    summary_keys = (
        "schema_version",
        "distribution_count",
        "record_file_count",
        "record_rows_total",
        "missing_record_targets",
        "record_hash_mismatches",
        "record_size_mismatches",
        "record_parse_errors",
        "record_integrity",
    )
    summary = {key: result[key] for key in summary_keys}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if args.details_output:
        args.details_output.parent.mkdir(parents=True, exist_ok=True)
        args.details_output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if result["record_integrity"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
