# ADR-003: SQLite + Content-Addressed Object Storage

## Status

Accepted

## Context

Need a storage solution that is zero-config, portable, and suitable for local single-user workloads.

## Decision

- SQLite for all metadata (runs, metrics, notes, tags)
- Content-addressed filesystem for artifacts (SHA-256 checksums)
- Layout: `.researchtrace/objects/<first-two-chars>/<remaining-chars>`
- Deduplication of identical artifacts
- Atomic writes via temp files + rename

## Consequences

- **Positive:** Zero configuration, portable, ACID transactions, deduplication
- **Negative:** Single-writer limitation, not suitable for distributed workloads
- **Future:** Could add PostgreSQL adapter for team deployments
