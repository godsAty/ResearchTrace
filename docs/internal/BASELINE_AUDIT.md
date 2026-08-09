# ResearchTrace Baseline Audit

Date: 2026-07-15
Auditor: Autonomous development agent

## Repository Structure

- Python source files: 39
- Python test files: 18
- TypeScript/TSX/CSS files: 29
- Python LOC (src): 5,061
- Python LOC (tests): 2,145
- Web LOC: 1,878

## Python Syntax

`python3 -m compileall -q src tests scripts examples` — PASS (exit 0)

## Dependencies Status

**NOT INSTALLED** — Network proxy blocks PyPI access.

Missing core packages:
- sqlalchemy, typer, rich, fastapi, pydantic, pydantic-settings
- alembic, uvicorn, pytest, pytest-cov, httpx
- ruff, mypy

Available:
- psutil 7.2.2
- Python 3.10.12

## Package Build Status

**CANNOT BUILD** — Requires hatchling (not installed, network blocked)

## Frontend Build Status

**CANNOT BUILD** — `web/package-lock.json` missing; npm/node not available in workspace

## Current Test Status

**CANNOT RUN** — pytest not installed

## Current Ruff/mypy Status

**CANNOT RUN** — ruff/mypy not installed

## Environment Blockers

1. PyPI proxy returns 403 Forbidden
2. No `pip install` possible for any dependency
3. No `npm` available in workspace
4. No `.git` repository initialized
5. Cannot run pytest, ruff, mypy, or build wheel

## Verified Code Fixes (by inspection)

The following fixes were applied and verified through code review:

1. **Metric dedup key**: Changed from `name` to `(name, step, epoch)` — multi-step metrics preserved
2. **CLI JSON output**: Uses `sys.stdout.write()` instead of Rich `console.print()` — no terminal wrapping
3. **CLI errors to stderr**: `_emit_error()` writes to stderr in JSON mode
4. **Domain exceptions**: `AmbiguousRunIdError` replaces `ValueError` in prefix resolution
5. **Subprocess pipe cleanup**: Explicit `stdout.close()`/`stderr.close()` after thread joins
6. **RunService lifecycle**: `try/finally` with `self.db.dispose()` on all exit paths; ABANDONED status on exception
7. **SPA fallback**: Catch-all route serves `index.html` for non-API paths
8. **Privacy docs**: Rewritten to match actual implementation
9. **SECURITY.md**: Updated to remove false claims

## Pending Work (requires build environment)

### Phase A (Release chain)
- Ruff format/lint pass
- mypy strict pass
- pytest full suite pass (currently 196 passed / 1 failed / 4 new tests unverified)
- coverage >= 75%
- Frontend build and wheel packaging
- Installed-wheel E2E verification

### Phase B (Evidence model)
- Metric series model
- Real Alembic migrations
- Run state machine
- Snapshot deduplication

### Phase C (Privacy and scale)
- Artifact classification and secret scanning
- Streaming logs
- Incremental filesystem capture
- Storage management commands

### Phase D (Web product)
- Artifact preview in UI
- Metric visualization charts
- Dashboard pagination
- URL-backed filters
- Playwright E2E tests
