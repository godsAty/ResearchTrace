# ADR-002: Deterministic Core Without Required LLMs

## Status

Accepted

## Context

AI-powered tools can be useful but introduce non-determinism, cost, and dependency on external services. Research requires reproducibility and trust in recorded data.

## Decision

The v0.1.0 core works entirely without AI:
- Metric extraction uses deterministic pattern matching
- Reports are grounded in recorded data only
- No external model SDKs as required dependencies
- No claims of AI understanding when only deterministic evidence exists

## Consequences

- **Positive:** Fully reproducible, no API costs, works offline, trustworthy
- **Negative:** No automated summaries or natural-language insights
- **Future:** Optional local LLM integration described in ROADMAP.md
