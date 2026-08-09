---
name: autonomous-decisions
description: Decisions made during autonomous development when user was away
type: project
---

# Autonomous Development Decisions

## D-A001: Metric deduplication key includes step and epoch

**Decision:** Dedup key changed from `(name)` to `(name, step, epoch)`.

**Why:** Previous implementation deleted all metrics with the same name except the first one, destroying time-series data like loss curves. This was the most severe data-loss bug in the project.

**How to apply:** When multiple sources report the same metric name+step+epoch, prefer `explicit_protocol` over `inferred_log`. Different steps are always preserved as separate records.

---

## D-A002: CLI JSON output bypasses Rich

**Decision:** All `--json` output uses `sys.stdout.write(json.dumps(...))` instead of `console.print(json.dumps(...))`.

**Why:** Rich wraps long strings at terminal width, inserting real newlines into JSON strings and breaking machine parsing. This was a fundamental contract violation.

**How to apply:** Any new CLI command with `--json` must use `_emit_json()`. Never use Rich for machine-readable output.

---

## D-A003: CLI errors write to stderr

**Decision:** Error messages in JSON mode use `_emit_error()` which writes to stderr.

**Why:** Machine consumers (shell scripts, CI) need to distinguish data output from error messages. Mixing errors into stdout corrupts JSON parsing.

**How to apply:** In JSON mode, stdout contains exactly one JSON document. All errors, warnings, and human messages go to stderr.

---

## D-A004: RunService uses try/finally for disposal

**Decision:** `execute_run()` wraps all logic in try/finally to ensure `self.db.dispose()` runs on every exit path.

**Why:** Any exception during capture (git, env, snapshot, database) would skip disposal, leaking SQLite connections. The run record would also stay in "running" forever.

**How to apply:** The except handler marks in-progress runs as ABANDONED. The finally handler always disposes the database.

---

## D-A005: SPA fallback for deep links

**Decision:** Added a catch-all FastAPI route that serves `index.html` for non-API paths.

**Why:** React Router uses client-side routing. Direct navigation to `/runs/some-id` would 404 because no physical file exists at that path.

**How to apply:** The catch-all is registered after all API routes, so `/api/v1/*` endpoints are unaffected. Only non-API paths fall through to the SPA handler.

---

## D-A006: Privacy documentation matches implementation

**Decision:** Rewrote privacy.md and SECURITY.md to accurately describe what is/isn't recorded, redacted, and stored.

**Why:** Previous documentation made false claims (`.rtraceignore`, `rtrace delete`, read-only Web UI, `.env` never read, artifact GC). These were security-relevant misrepresentations.

**How to apply:** When adding new features, update privacy.md simultaneously. Never claim a privacy feature exists until it's implemented and tested.

---

## D-A007: Cannot install dependencies in current environment

**Decision:** Document environment limitation in BLOCKERS.md rather than making unverifiable claims.

**Why:** The workspace proxy returns 403 for PyPI. Without sqlalchemy, typer, pytest, etc., no tests can run, no wheel can build, and no quality gates can be verified.

**How to apply:** All code changes are verified by inspection only. The user must run quality gates in an environment with network access.

---

## D-A008: Audit documents moved to docs/internal/history/

**Decision:** All audit reports and development prompts moved from repository root to internal directory.

**Why:** Public repository root should not contain internal development artifacts, multi-round audit reports, or agent prompt templates.

**How to apply:** Future internal documents go to `docs/internal/`. Public-facing docs stay in root or `docs/`.
