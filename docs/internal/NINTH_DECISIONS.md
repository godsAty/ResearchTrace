---
name: ninth-decisions
description: Decisions for ninth audit recovery mission
type: project
---

# Ninth Audit Decisions

## D-9001: Preserve all Codex fixes

**Decision:** Do not rewrite or revert Codex's four fixes. Review, integrate, and build on them.

**Why:** Codex provided verified regression tests and Windows execution evidence. Rewriting would lose verified work.

**How to apply:** When touching SPA, Run ID, ProcessRunner, or verifier files, extend rather than replace.

---

## D-9002: Metric dedup must preserve all evidence

**Decision:** Only exact duplicate evidence (same name+step+epoch+value+source_type+source_reference) is removed. Different values, different sources, and repeated no-step observations are all preserved.

**Why:** Auditor confirmed current dedup deletes conflicting evidence, violating the documented contract.

**How to apply:** Rewrite `deduplicate_metrics()` to use full evidence tuple as key.

---

## D-9003: Init must be idempotent reconciliation

**Decision:** `rtrace init` always ensures config, dirs, database, Project row, and schema exist. Never early-returns just because TOML exists.

**Why:** Deleting the Project row and re-running init leaves the project in a broken state.

---

## D-9004: Sensitive dir matching by path components

**Decision:** Check each path component against sensitive dir names, not just string prefix.

**Why:** `sub/.aws/config` doesn't match `.aws/` prefix but `.aws` is a path component at depth 2.

---

## D-9005: Symlink cycle detection via visited inodes

**Decision:** Track visited (st_dev, st_ino) pairs. Skip directories already visited.

**Why:** `os.walk(followlinks=True)` follows symlink cycles indefinitely.

---

## D-9006: FileChange evidence from snapshots, not artifact copy

**Decision:** Build FileChange fingerprints from pre/post snapshot data, not from whether the file was copied to the object store.

**Why:** Metadata-only files lose their checksum when not copied as artifacts.

---

## D-9007: Doctor only repairs confirmed-dead runs

**Decision:** Check owner PID liveness before marking runs as abandoned. If no PID recorded, use age threshold (24+ hours).

**Why:** Legitimate experiments can run for hours or days.

---

## D-9008: No fabrication

**Decision:** Never hand-write lock files, frontend assets, or test results. If tools unavailable, document in BLOCKERS.md.
