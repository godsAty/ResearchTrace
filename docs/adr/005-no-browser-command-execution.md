# ADR-005: No Browser-Triggered Command Execution

## Status

Accepted

## Context

A local web server that can execute arbitrary commands is a security risk, even when bound to localhost.

## Decision

The web UI can:
- Display replay commands
- Copy commands to clipboard

The web UI cannot:
- Execute commands
- Trigger runs
- Modify the filesystem

Actual execution remains a CLI-only action.

## Consequences

- **Positive:** No remote code execution risk, safe to run the web server
- **Negative:** Less convenient for replay workflows
- **Trade-off:** Users must switch to terminal to execute
