---
name: seventh-decisions
description: Decisions for seventh audit recovery mission
type: project
---

# Seventh Audit Decisions

## D-7001: SPA path traversal fix uses resolve+relative_to

**Decision:** All static file serving resolves the candidate path and enforces containment via `resolved.relative_to(static_root.resolve())`.

**Why:** Auditor confirmed `/%2e%2e/__init__.py` returns Python source files. This is a real local-file disclosure.

**How to apply:** One shared `_safe_static_path()` function used by the catch-all route. Rejects NUL, absolute paths, encoded traversal, symlink escapes.

---

## D-7002: Project row created during init

**Decision:** `rtrace init` creates or updates the single Project row in the database.

**Why:** After init, `/api/v1/project` returns 404 and `rtrace list` says "Project not initialized" — both are wrong.

**How to apply:** `ProjectService.init_project()` calls `ProjectRepository.get_or_create()` after `init_database()`.

---

## D-7003: Doctor tests must match actual behavior

**Decision:** Source-checkout Doctor tests expect exit 1 (placeholder frontend). Only installed-wheel tests with real assets expect exit 0.

**Why:** Weakening Doctor to pass stale tests is explicitly prohibited.

**How to apply:** Split tests: `test_doctor_source_checkout_expects_frontend_error` and a future `test_doctor_installed_wheel_expects_ok`.

---

## D-7004: Metric dedup preserves all evidence

**Decision:** Only exact duplicate evidence (same name+step+epoch+value+source) is removed. Different values at same key are preserved with conflict flag.

**Why:** Current dedup deletes conflicting evidence, violating "never delete different values at same key".

**How to apply:** Rewrite dedup to compare full evidence tuples, not just priority.

---

## D-7005: Shared Run ID resolver

**Decision:** One `resolve_run_id(session, prefix)` function used everywhere. Returns typed result or raises typed exception.

**Why:** CLI and API handle Run ID errors inconsistently. Some paths catch AmbiguousRunIdError, others don't.

**How to apply:** `resolve_run_id` returns `Run` or raises `RunNotFoundError`/`AmbiguousRunIdError`. API maps to 404/409. CLI maps to exit 1/2.

---

## D-7006: No fabrication

**Decision:** Never hand-write `package-lock.json`, `uv.lock`, frontend assets, or test results.

**Why:** Audit explicitly prohibits this.

---

## D-7007: Subprocess process groups

**Decision:** On POSIX, child processes run in a new session (`os.setsid`). Signals are sent to the process group. On Windows, use `CREATE_NEW_PROCESS_GROUP`.

**Why:** Grandchildren can survive and hold pipes without process groups.

**How to apply:** Add `start_new_session=True` to Popen on POSIX. Send signals via `os.killpg`.
