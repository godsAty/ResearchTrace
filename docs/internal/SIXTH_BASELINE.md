# Sixth Baseline — ResearchTrace

Date: 2026-07-15
Source: ResearchTrace_Sixth_Audit_and_Long_Work_Mission.md

## Environment

| Tool | Version | Status |
|------|---------|--------|
| Python | 3.10.12 | Available |
| uv | 0.11.19 | Available (no network) |
| Node.js | v22.22.3 | Available |
| npm | 10.9.8 | Available (no cache, no lock file) |
| git | 2.34.1 | Available |
| psutil | 7.2.2 | Installed |

All other dependencies NOT installed: sqlalchemy, typer, rich, fastapi, pydantic, pydantic-settings, alembic, uvicorn, pytest, httpx, ruff, mypy.

Network: DNS unreachable, PyPI proxy returns 403. No pip/uv/npm cache.

## Verification Results (this session)

| Command | Exit | Result |
|---------|-----:|--------|
| `python3 -m compileall -q src tests scripts examples` | 0 | PASS |
| `python3 scripts/check_imports.py` | 1 | 13/25 pass (12 fail: missing deps) |
| `python3 scripts/static_contract_checks.py` | 0 | 17/17 pass (static only) |

## Audit-Report Verified Results (from auditor's environment)

| Check | Result |
|-------|--------|
| pytest complete suite | 255 passed, 2 failed (257 total) |
| Coverage | 64% |
| ResourceWarning subset | 215 passed |
| Long command JSON | Valid, fix effective |
| Multi-step metrics | 3 steps preserved |
| 20x ProcessRunner | FD/thread delta = 0 |
| wheel React UI | Missing (placeholder only) |
| package-lock.json | Missing |
| Ruff/mypy | Not verified by auditor |

## Two Known Test Failures

1. `TestCLIInit.test_init_uninitialized_git_repo_gives_clean_error` — error written to stdout not stderr
2. `TestCompareEndpoint.test_compare` — fixture creates only 1 run, API requires 2+

## File Counts

- Python src: 39 files
- Python tests: 20 files
- Web: 29 files
- Python LOC (src): ~5,061
- Python LOC (tests): ~2,145
- Web LOC: ~1,878

## Cleanup Done

- Removed `__pycache__/`, `*.pyc`, `.pytest_cache/`
- Removed `.venv/` created in previous session
