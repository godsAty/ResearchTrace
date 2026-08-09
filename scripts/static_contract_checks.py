"""Static contract checks for ResearchTrace.

Verifies code-level invariants without requiring runtime execution of the full suite.
Run: python scripts/static_contract_checks.py

Exit 0 = all checks pass, non-zero = failures found.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = ROOT / "src" / "researchtrace"
TESTS = ROOT / "tests"
DOCS = ROOT / "docs"

results: list[dict] = []


def check(name: str, passed: bool, detail: str = "") -> None:
    status = "PASS" if passed else "FAIL"
    print(f"  {status}  {name}" + (f" -- {detail}" if detail else ""))
    results.append({"name": name, "passed": passed, "detail": detail})


def read_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, FileNotFoundError):
        return ""


def find_silent_broad_excepts(path: Path) -> list[tuple[int, str]]:
    """Return broad exception handlers whose body is exactly ``pass``."""
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"{path}: unable to read Python source: {exc}") from exc
    except SyntaxError as exc:
        raise ValueError(
            f"{path}:{exc.lineno}:{exc.offset}: Python syntax error: {exc.msg}"
        ) from exc

    findings: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler) or len(node.body) != 1:
            continue
        if not isinstance(node.body[0], ast.Pass):
            continue
        exception = node.type
        if isinstance(exception, ast.Name) and exception.id in {"Exception", "BaseException"}:
            findings.append((node.lineno, exception.id))
    return findings


def main() -> int:
    print("=" * 60)
    print("ResearchTrace Static Contract Checks")
    print("=" * 60)

    # 1. CLI JSON paths use raw writer, not Rich console.print(json.dumps(...))
    print("\n[1] CLI JSON output paths")
    cli_app = read_file(SRC / "cli" / "app.py")
    json_dump_patterns = re.findall(r"console\.print\(json\.dumps\(", cli_app)
    emit_json_calls = re.findall(r"_emit_json\(", cli_app)
    check(
        "CLI JSON uses _emit_json, not console.print(json.dumps)",
        len(json_dump_patterns) == 0,
        f"Found {len(json_dump_patterns)} console.print(json.dumps) and {len(emit_json_calls)} _emit_json calls",
    )

    # 2. CLI errors use stderr
    print("\n[2] CLI error output")
    emit_error_calls = re.findall(r"_emit_error\(", cli_app)
    check(
        "CLI has _emit_error helper for stderr",
        len(emit_error_calls) > 0,
        f"Found {len(emit_error_calls)} _emit_error calls",
    )

    # 3. Metric dedup preserves steps
    print("\n[3] Metric deduplication")
    dedup_mod = read_file(SRC / "metrics" / "dedup.py")
    has_step_in_key = "m.name, m.step, m.epoch" in dedup_mod or "(m.name, m.step, m.epoch)" in dedup_mod
    check(
        "Metric dedup key includes step and epoch",
        has_step_in_key,
        "Key should be (name, step, epoch) in metrics/dedup.py" if not has_step_in_key else "Confirmed in metrics/dedup.py",
    )

    # 4. create_session_factory has no Path overload
    print("\n[4] Database session factory")
    db_mod = read_file(SRC / "storage" / "database.py")
    has_path_union = "Union[Path, Engine]" in db_mod or "Path | Engine" in db_mod
    check(
        "create_session_factory accepts only Engine (no Path)",
        not has_path_union,
        "Still has Path overload" if has_path_union else "Clean",
    )

    # 5. ProjectDatabase lifecycle
    print("\n[5] Database lifecycle")
    cli_code = read_file(SRC / "cli" / "app.py")
    uses_project_db = "ProjectDatabase" in cli_code
    check(
        "CLI uses ProjectDatabase context manager",
        uses_project_db,
    )

    # 6. No placeholder frontend treated as success
    print("\n[6] Frontend placeholder detection")
    build_py = read_file(ROOT / "scripts" / "build.py")
    checks_placeholder = "Frontend not built" in build_py
    check("build.py checks for placeholder text", checks_placeholder)

    # 7. No broad except Exception: pass in critical paths
    print("\n[7] Silent exception handling")
    silent_excepts = 0
    syntax_errors = 0
    for py_file in SRC.rglob("*.py"):
        try:
            findings = find_silent_broad_excepts(py_file)
        except ValueError as exc:
            syntax_errors += 1
            print(f"    ERROR: {exc}")
            continue
        for line_num, exception_name in findings:
            silent_excepts += 1
            print(
                f"    WARNING: {py_file.relative_to(ROOT)}:{line_num} "
                f"except {exception_name}: pass"
            )
    check(
        "No broad except Exception: pass in src",
        silent_excepts == 0 and syntax_errors == 0,
        f"Found {silent_excepts} silent exception handlers and {syntax_errors} syntax errors",
    )

    # 8. Documentation uses .researchtrace not .rtrace
    print("\n[8] Documentation accuracy")
    wrong_refs = 0
    for md_file in DOCS.rglob("*.md"):
        rel = str(md_file.relative_to(DOCS))
        if rel.startswith("internal/history") or rel.startswith("internal\\history"):
            continue
        content = read_file(md_file)
        if ".rtrace/" in content or ".rtraceignore" in content or "rtrace delete" in content:
            if md_file.name == "decisions-and-assumptions.md":
                print(
                    "    INFO: docs/internal/decisions-and-assumptions.md "
                    "documents historical names"
                )
                continue
            wrong_refs += 1
            print(f"    WARNING: {md_file.relative_to(ROOT)} references old .rtrace names")
    check(
        "Docs use .researchtrace (not .rtrace)",
        wrong_refs == 0,
        f"Found {wrong_refs} files with old references",
    )

    # 9. Sensitive file patterns
    print("\n[9] Sensitive file patterns")
    fs_col = read_file(SRC / "capture" / "fs_collector.py")
    has_env = ".env" in fs_col
    has_pem = ".pem" in fs_col
    has_key = ".key" in fs_col or "id_rsa" in fs_col
    has_creds = "credentials" in fs_col.lower()
    check("Sensitive patterns include .env", has_env)
    check("Sensitive patterns include .pem/.key", has_pem and has_key)
    check("Sensitive patterns include credentials", has_creds)

    # 10. SPA fallback exists
    print("\n[10] SPA routing")
    api_app = read_file(SRC / "api" / "app.py")
    has_catch_all = "full_path:path" in api_app
    has_file_response = "FileResponse" in api_app
    check("SPA catch-all route exists", has_catch_all)
    check("FileResponse imported for SPA", has_file_response)

    # 11. UTCDateTime type decorator
    print("\n[11] UTC time handling")
    models = read_file(SRC / "domain" / "models.py")
    has_utc_type = "UTCDateTime" in models
    has_utc_now = "_utc_now" in models or "datetime.now(timezone.utc)" in models
    check("UTCDateTime TypeDecorator exists", has_utc_type)
    check("UTC-aware datetime factory used", has_utc_now)

    # 12. AmbiguousRunIdError exists
    print("\n[12] Domain exceptions")
    exc_mod = read_file(SRC / "exceptions.py")
    has_ambiguous = "AmbiguousRunIdError" in exc_mod
    check("AmbiguousRunIdError defined", has_ambiguous)
    repos = read_file(SRC / "storage" / "repositories.py")
    uses_ambiguous = "AmbiguousRunIdError" in repos
    check("Repository uses AmbiguousRunIdError", uses_ambiguous)

    # Summary
    print("\n" + "=" * 60)
    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    failed_count = total - passed_count
    print(f"Results: {passed_count}/{total} passed, {failed_count} failed")
    print("=" * 60)
    return 1 if failed_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
