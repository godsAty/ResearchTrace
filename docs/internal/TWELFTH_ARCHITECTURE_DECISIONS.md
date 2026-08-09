# ResearchTrace Architecture Decisions — Twelfth Phase

Date: 2026-07-16

## AD-001: Product completion before hardening

**Decision:** Complete all major product modules end-to-end before final Codex hardening pass.

**Why:** Repeated micro-fixes on isolated issues block overall progress. Once all modules are integrated, Codex can do a single comprehensive hardening pass.

---

## AD-002: Two-attempt rule for hard problems

**Decision:** After two materially different approaches fail on a hard problem, record it in FINAL_HARDENING_BACKLOG.md and continue.

**Why:** Prevents indefinite loops on platform-specific timing, race conditions, or edge cases.

---

## AD-003: Evidence Model v2 with legacy compatibility

**Decision:** New MetricSeries/MetricPoint/MetricEvidence tables alongside legacy Metric table. New writes go to v2, old data readable through legacy layer.

**Why:** Allows incremental migration without breaking existing data.

---

## AD-004: Fail-closed artifact privacy

**Decision:** Any scan result other than CLEAN defaults to METADATA_ONLY. COPY_VERBATIM only after explicit clean scan.

**Why:** Prevents secret leakage through unscanned files.

---

## AD-005: Shared DTOs for CLI and API

**Decision:** Pydantic models used by both API responses and CLI JSON output.

**Why:** Prevents schema drift between machine interfaces.

---

## AD-006: Config is name authority

**Decision:** `.researchtrace.toml` is the authoritative source for project name. DB synced to match on init.

**Why:** Single source of truth prevents config/DB divergence.

---

## AD-007: Codex SPA/Run ID/Process/Verifier architecture preserved

**Decision:** All Codex security fixes are the baseline. Extend, never revert.

**Why:** These were independently verified on Windows and Linux.
