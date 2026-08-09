# Offline Change Review — ResearchTrace

Date: 2026-07-15
Reviewer: Static analysis + code inspection (no runtime verification possible)

## Verification Summary

| Command | Exit Code | Result |
|---------|--------:|--------|
| `python3 -m compileall -q src tests examples` | 0 | PASS |
| `python3 -m py_compile scripts/static_contract_checks.py` | 0 | PASS |
| `python3 scripts/static_contract_checks.py` | 0 | PASS (17/17 checks) |
| `python3 scripts/check_imports.py` | 1 | 13/25 pass, 12 fail (missing sqlalchemy, typer, rich, fastapi, pydantic) |
| `pytest` | N/A | BLOCKED (pytest not installed) |
| `ruff format --check .` | N/A | BLOCKED (ruff not installed) |
| `ruff check .` | N/A | BLOCKED (ruff not installed) |
| `mypy src` | N/A | BLOCKED (mypy not installed) |
| `npm ci --prefix web` | N/A | BLOCKED (no network, no lock file) |
| `python -m build` | N/A | BLOCKED (hatchling not installed) |

---

## Subsystem Reviews

### 1. Metric Deduplication

**Intended behavior:** Metrics with same `(name, step, epoch)` deduplicate by source priority. Different steps are always preserved as separate records.

**Changed files:** `src/researchtrace/services/run_service.py`

**Key change:** Dedup dict key changed from `m.name` to `(m.name, m.step, m.epoch)`.

**Verification:**
- Static check: PASS (key confirmed in source)
- New test: `tests/unit/test_metric_dedup.py` (6 tests, cannot run)
- Possible regression: If two different extractors produce the same metric with `step=None`, only the higher-priority one is kept. This is correct behavior.

**Missing verification:** Runtime execution of multi-step training script, database content inspection.

---

### 2. Subprocess Pipe Closure

**Intended behavior:** stdout/stderr pipes explicitly closed after reader threads join; monitor thread stopped deterministically.

**Changed files:** `src/researchtrace/capture/process_runner.py`

**Key changes:**
- `child_process.stdout.close()` and `child_process.stderr.close()` in finally block
- Monitor thread `stop_event.set()` + `join(timeout=3)` in finally block
- Entire run_command wrapped in try/finally

**Verification:**
- Code inspection: finally block structure is correct
- Possible regression: If pipe close raises on already-closed pipe, the except in finally could mask other errors. The code uses broad exception handling in finally which is acceptable for cleanup.

**Missing verification:** `pytest -W error::ResourceWarning`, 100-run stress test, thread count measurement.

---

### 3. RunService Exception Finalization

**Intended behavior:** Any exception after run creation marks the run as ABANDONED and always disposes the database.

**Changed files:** `src/researchtrace/services/run_service.py`

**Key changes:**
- `try/except/finally` wrapping `execute_run` body
- except handler marks in-progress runs as ABANDONED
- finally always calls `self.db.dispose()`

**Verification:**
- Code inspection: try/except/finally structure is correct
- Possible regression: If the except handler's own database access fails, the inner exception is caught and appended to warnings. The finally block still runs.

**Missing verification:** Runtime test with simulated exception during capture.

---

### 4. CLI JSON Output

**Intended behavior:** `--json` flags produce valid JSON on stdout via `sys.stdout.write()`. Errors go to stderr.

**Changed files:** `src/researchtrace/cli/app.py`

**Key changes:**
- Added `_emit_json(data)` using `sys.stdout.write(json.dumps(...))`
- Added `_emit_error(message)` using `sys.stderr.write(...)`
- Replaced 4 `console.print(json.dumps(...))` calls
- Added 3 `_emit_error` calls for JSON-mode errors

**Verification:**
- Static check: PASS (0 console.print(json.dumps), 4 _emit_json calls, 3 _emit_error calls)
- Possible regression: `json.dumps` with `default=str` may serialize unexpected types. This is intentional for datetime objects.

**Missing verification:** Runtime test with very long command strings, Unicode, Windows paths.

---

### 5. Sensitive File Denylist

**Intended behavior:** `.env`, SSH keys, credential files are never read, hashed, or copied during snapshots.

**Changed files:** `src/researchtrace/capture/fs_collector.py`, `src/researchtrace/services/run_service.py`

**Key changes:**
- Added `SENSITIVE_FILE_PATTERNS` list (22 patterns)
- Added `_is_sensitive()` function
- Snapshot loop skips sensitive files entirely
- Artifact copy loop skips sensitive files with warning
- Metric extraction loop skips sensitive files

**Verification:**
- Static check: PASS (.env, .pem, .key, credentials all present)
- New test: `tests/unit/test_sensitive_files.py` (19 tests, cannot run)
- Possible regression: Legitimate research artifacts matching patterns (e.g., a model file named `model.key`) would be skipped. The patterns are conservative.

**Missing verification:** Runtime test creating `.env` file and verifying it's not in object store or export.

---

### 6. SPA Fallback Route

**Intended behavior:** Non-API routes serve `index.html` for client-side routing.

**Changed files:** `src/researchtrace/api/app.py`

**Key changes:**
- Added catch-all route `/{full_path:path}` at end of `_register_routes`
- Serves physical file if exists, falls back to `index.html`

**Verification:**
- Static check: PASS (catch-all exists, FileResponse imported)
- Possible regression: If an API route is accidentally not registered before the catch-all, it would return `index.html` instead of 404. All `/api/v1/*` routes are registered first.

**Missing verification:** Runtime test navigating to `/runs/some-id` and receiving React app.

---

### 7. Database Indexes

**Intended behavior:** Frequently queried columns have database indexes for performance.

**Changed files:** `src/researchtrace/domain/models.py`

**Key changes:** `index=True` added to: Run.project_id, Run.status, Metric.run_id, Metric.name, FileChange.run_id, Note.run_id, Artifact.checksum

**Verification:** Code inspection confirms `index=True` on all listed columns.
**Missing verification:** EXPLAIN QUERY PLAN on actual SQLite database.

---

### 8. Documentation Accuracy

**Intended behavior:** All public docs use `.researchtrace` naming, not `.rtrace`.

**Changed files:** `docs/architecture.md`, `docs/data-model.md`, `docs/development.md`, `docs/troubleshooting.md`

**Verification:** Static check: PASS (0 old references in public docs, only in internal/history)

---

### 9. Silent Exception Handling

**Intended behavior:** No broad `except Exception: pass` in source code.

**Changed files:** `api/app.py`, `process_runner.py`, `resource_monitor.py`, `config/settings.py`

**Verification:** Static check: PASS (0 silent handlers found)

---

## Unverified Items (require runtime environment)

1. pytest full suite pass
2. pytest coverage >= 75%
3. ruff format/lint pass
4. mypy strict pass
5. Frontend build (npm ci/lint/typecheck/test/build)
6. Wheel build and installation
7. Installed-wheel E2E
8. Multi-step metric database content
9. Subprocess resource cleanup (ResourceWarning)
10. SPA fallback with real React app
11. Sensitive file exclusion in real export
