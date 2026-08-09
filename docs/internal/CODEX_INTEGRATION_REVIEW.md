# Codex Integration Review

Date: 2026-07-16

## Reviewed Files

Codex modified 19 files across 4 issues:

### Issue 1: SPA Path Safety
- `src/researchtrace/api/static_paths.py` (new) — Path classification with STATIC_FILE, SPA_ROUTE, INVALID_PATH, NOT_FOUND, API_PATH
- `src/researchtrace/api/app.py` — Uses static_paths classification
- `tests/unit/test_spa_security.py` (new) — 19 tests

**Review:** Static path classification is a clean design. The explicit enum prevents ambiguity between invalid paths and SPA routes. Preserved.

### Issue 2: Run ID Validation
- `src/researchtrace/exceptions.py` — Added InvalidRunIdError
- `src/researchtrace/services/run_resolver.py` — RunIdentifier validation, RunResolver
- `src/researchtrace/storage/repositories.py` — SQL LIKE wildcard escaping
- `src/researchtrace/api/app.py` — Structured error responses (400/404/409)
- `src/researchtrace/cli/app.py` — Exit code mapping
- `tests/unit/test_run_identifier.py` (new) — 47 tests

**Review:** RunIdentifier class validates UUID prefix format. SQL wildcards properly escaped. Error mapping is consistent. Preserved.

### Issue 3: Process Tree Management
- `src/researchtrace/capture/process_runner.py` — Job Object on Windows, process group on POSIX, timeout support
- `src/researchtrace/services/run_service.py` — Timeout propagation
- `src/researchtrace/cli/app.py` — `--timeout` flag
- `tests/unit/test_process_runner.py` (new) — 11 tests (8 passed, 3 POSIX-only skipped on Windows)

**Review:** Windows uses delayed launcher + Job Object. POSIX uses new session + SIGTERM/SIGKILL. Timeout propagation from CLI through service to runner. Preserved.

### Issue 4: Release Verifier
- `scripts/verify_release.py` — Complete rewrite with staging, SHA-256, fresh venv, offline install, `python -I`
- `tests/unit/test_release_verifier.py` (new) — 6 tests

**Review:** Verifier correctly rejects placeholder frontend. Uses temporary staging directory. Clears PYTHONPATH/PYTHONHOME. Preserved.

## Integration Status

All Codex fixes preserved. No reverts needed. Ready to build on this foundation.
