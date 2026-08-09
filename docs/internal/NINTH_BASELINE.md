# Ninth Baseline — ResearchTrace

Date: 2026-07-16

## Environment

| Tool | Version |
|------|---------|
| Python | 3.10.12 |
| uv | 0.11.19 |
| Node.js | v22.22.3 |
| npm | 10.9.8 |
| git | 2.34.1 |
| psutil | 7.2.2 |

Network: DNS unreachable, PyPI proxy 403. No pytest/ruff/mypy/sqlalchemy/typer/fastapi.

## Codex Results (from CODEX_FIX_REPORT.md)

- Full pytest: 346 passed, 7 skipped (Windows, 3 consecutive runs)
- ResourceWarning mode: 346 passed, 7 skipped, no ResourceWarning
- SPA security: 18 passed, 1 skipped
- Run ID: 47 passed
- Process runner: 8 passed, 3 skipped
- Release verifier: 6 passed

## Independent Linux Audit Results

- Non-ProcessRunner tests: 342 passed
- Coverage: 69%
- SPA security: 19 passed
- Release verifier: correctly rejects (exit 1)

## File Counts

- Python src: 42 files
- Python tests: 25 files
- Web: 29 files

## Codex New Files

- `src/researchtrace/api/static_paths.py` — SPA path classification
- `tests/unit/test_spa_security.py` — 19 SPA security tests
- `tests/unit/test_run_identifier.py` — 47 Run ID tests
- `tests/unit/test_process_runner.py` — Process lifecycle tests
- `tests/unit/test_release_verifier.py` — Verifier tests

## Known Remaining Issues (from auditor)

- P0-1: Artifact secrets enter object store and Export
- P0-2: Nested sensitive dirs not pruned (sub/.aws/config)
- P0-3: follow_symlinks cycle (a/loop → a/)
- P0-4: init reconciliation not idempotent
- P0-5: Metric dedup loses conflicting evidence
- P0-6: CLI Compare compresses metric series
- P0-7: API filtered total incorrect
- P0-8: FileChange coupled to artifact copy
- P0-9: Doctor stale repair unsafe
- P0-10: Alembic empty placeholder
