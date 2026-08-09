# ADR-004: Wrapper-Based Zero-Intrusion Capture

## Status

Accepted

## Context

Requiring researchers to modify their code or import an SDK creates adoption friction. Different experiments use different languages and frameworks.

## Decision

Primary capture via command wrapper:
```bash
rtrace run -- python train.py --seed 42
```
- Uses `subprocess.Popen` with `shell=False`
- Captures stdout/stderr via threaded readers
- Optional explicit metric protocol (`RTRACE_METRIC`) as supplement
- No SDK import required

## Consequences

- **Positive:** Zero code changes needed, works with any language
- **Negative:** Cannot capture internal state without explicit instrumentation
- **Trade-off:** Interactive programs not fully supported in v0.1.0
