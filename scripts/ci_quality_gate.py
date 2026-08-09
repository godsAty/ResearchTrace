"""Run Python quality checks only on files changed by the current revision."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZERO_SHA = "0" * 40
EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def _resolve_base(base: str, head: str) -> str:
    if (
        base != ZERO_SHA
        and _git("cat-file", "-e", f"{base}^{{commit}}", check=False).returncode == 0
    ):
        return base
    parent = _git("rev-parse", f"{head}^", check=False)
    if parent.returncode == 0:
        return parent.stdout.strip()
    return EMPTY_TREE_SHA


def _changed_python_files(base: str, head: str) -> list[str]:
    resolved_base = _resolve_base(base, head)
    result = _git(
        "diff",
        "--name-only",
        "--diff-filter=ACMR",
        resolved_base,
        head,
        "--",
        "*.py",
    )
    return [line for line in result.stdout.splitlines() if (ROOT / line).is_file()]


def _run(command: list[str]) -> None:
    print(f"quality command: {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--check", choices=("format", "lint", "mypy"), required=True)
    args = parser.parse_args()

    changed = _changed_python_files(args.base, args.head)
    print(f"changed Python files ({len(changed)}): {changed}")
    if args.check == "mypy":
        changed = [path for path in changed if path.startswith("src/researchtrace/")]
    if not changed:
        print(f"No changed Python files require the {args.check} check.")
        return 0

    if args.check == "format":
        _run(["ruff", "format", "--check", "--diff", *changed])
    elif args.check == "lint":
        _run(["ruff", "check", *changed])
    else:
        _run(["mypy", *changed])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
