---
name: eleventh-decisions
description: Decisions for eleventh audit recovery
type: project
---

# Eleventh Audit Decisions

## D-11001: Fix POSIX helpers with real files, not one-liners

**Decision:** Create separate helper Python files for signal, timeout, and tree tests. Never use `python -c` with complex control flow.

**Why:** Auditor confirmed the one-liner `if sys.run_line_buffering:` evaluates to False, so READY is never sent.

---

## D-11002: Artifact scan must fail-closed

**Decision:** When scan returns non-CLEAN (TOO_LARGE, READ_ERROR, BINARY, NOT_SCANNED), default to METADATA_ONLY, not COPY_VERBATIM.

**Why:** Auditor confirmed large.txt, CSV, and small.json all leak secrets because non-CLEAN results are treated as clean.

---

## D-11003: JSON files must be scanned before copy

**Decision:** JSON files under the size threshold should go through secret scanning, not be classified as RESEARCH (which skips scanning).

**Why:** JSON files can contain API keys and tokens.

---

## D-11004: Doctor uses ORM typed query, not raw SQL

**Decision:** Use SQLAlchemy ORM queries for datetime comparisons, not raw SQL that returns strings.

**Why:** SQLite returns datetime as string; `.tzinfo` fails on strings.

---

## D-11005: Timeout cleanup must have bounded duration

**Decision:** SIGTERM grace ≤ 0.5s, SIGKILL grace ≤ 1s. Total cleanup overhead should not exceed 2s.

**Why:** Current 1s+2s grace causes 5s total for a 0.5s timeout.

---

## D-11006: Signal exit codes must be explicit

**Decision:** SIGINT → 130, SIGTERM → 143, timeout → 124. Store these explicitly.

---

## D-11007: Preserve Codex architecture

**Decision:** SPA, Run ID, Process tree, verifier fixes from Codex are preserved.
