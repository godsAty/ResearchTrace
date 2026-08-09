# ADR-001: Local-First Architecture

## Status

Accepted

## Context

Research data can be sensitive or proprietary. Many experiment tracking tools require cloud accounts, external servers, or API keys. This creates barriers to adoption and raises privacy concerns.

## Decision

ResearchTrace stores all data locally by default:
- SQLite database in `.researchtrace/`
- Content-addressed object store in `.researchtrace/objects/`
- Web server binds to `127.0.0.1` only
- No telemetry or analytics
- No accounts or API keys required
- Works fully offline

## Consequences

- **Positive:** Zero setup friction, no privacy concerns, works offline, no vendor lock-in
- **Negative:** No built-in collaboration, no remote backup, limited to single-machine workflows
- **Future:** Team sync and optional encrypted cloud backup are on the roadmap
