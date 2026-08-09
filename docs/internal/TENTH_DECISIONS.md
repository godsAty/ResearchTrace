---
name: tenth-decisions
description: Decisions for tenth audit recovery
type: project
---

# Tenth Audit Decisions

## D-10001: Fix metric dedup tests to match evidence-preserving semantics

**Decision:** Update the two failing dedup tests to verify that different sources and different values at the same step ARE preserved. The old tests asserted priority-based deletion which contradicts the evidence model.

**Why:** The auditor says "don't just change assertions to mask semantic problems." The correct fix is: (1) ensure the production code correctly preserves all non-duplicate evidence, (2) update tests to verify this behavior, (3) add a canonical point concept for UI display.

**How to apply:** Fix `_evidence_key` to include all distinguishing fields. Update tests to expect preservation of different values/sources. Add helper for selecting canonical/final point from a series.

---

## D-10002: POSIX signal tests use readiness handshake

**Decision:** Replace fixed `sleep(0.5)` with a pipe-based readiness handshake. Helper writes "READY\n" after installing signal handler. Test reads READY before sending signal.

**Why:** Python interpreter startup can exceed 0.5 seconds. Signals sent before handler installation are lost.

**How to apply:** Modify test helper script to write READY to stdout after handler setup. Test reads line before sending signal.

---

## D-10003: Timeout test uses shell helper or ready pipe

**Decision:** Don't depend on Python interpreter starting within 0.5 seconds. Use a helper that writes READY then sleeps.

**Why:** Auditor confirmed Python startup exceeds 0.5s in some environments, causing the test to timeout before any output.

---

## D-10004: Process group warning check uses psutil wait

**Decision:** After SIGKILL, use psutil to wait for the specific PID to actually disappear, with a short grace period, before warning.

**Why:** Brief zombie/group visibility after SIGKILL is normal kernel behavior, not a bug.

---

## D-10005: Don't push Codex security architecture

**Decision:** All SPA, Run ID, Process tree, and verifier changes from Codex are preserved and extended, never reverted.

---

## D-10006: Init reconciliation updates wrong metadata

**Decision:** `rtrace init` must update Project row if root_path or name are stale, not just create missing rows.

**Why:** Auditor showed that deleting then re-creating with wrong metadata leaves it wrong.
