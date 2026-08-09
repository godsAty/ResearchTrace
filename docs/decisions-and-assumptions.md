# Decisions and Assumptions

## Decision Log

### D001: Local-first architecture
**Decision:** All data stays on the user's machine by default.
**Rationale:** Research data may be sensitive or proprietary. No external dependencies for core functionality.
**Trade-off:** No built-in collaboration. Team sync is a future feature.

### D002: Deterministic core without required LLMs
**Decision:** v0.1.0 has zero AI/LLM dependencies.
**Rationale:** Reliability, reproducibility, and offline capability. AI should supplement, not replace, deterministic evidence.
**Trade-off:** No automated experiment summaries or natural-language insights.

### D003: SQLite + content-addressed object storage
**Decision:** SQLite for metadata, content-addressed filesystem for artifacts.
**Rationale:** Zero-config, portable, sufficient for single-user local workloads. Content-addressing enables deduplication.
**Trade-off:** Not suitable for multi-user concurrent access without additional tooling.

### D004: Wrapper-based zero-intrusion capture
**Decision:** `rtrace run -- command` wraps experiments without code modification.
**Rationale:** Lower adoption barrier. Works with any language or framework.
**Trade-off:** Some information (e.g., internal model state) requires explicit instrumentation.

### D005: No browser-triggered arbitrary command execution
**Decision:** The web UI can display replay commands but cannot execute them.
**Rationale:** Security. A local web server should not be a remote code execution vector.
**Trade-off:** Less convenient for replay; user must copy-paste to terminal.

## Assumptions

### A001: Single project per repository
Each Git repository (or working directory) maps to one ResearchTrace project with one database.

### A002: Non-interactive workloads
v0.1.0 is optimized for scripts and programs that run to completion. Interactive programs (REPLs, GUIs) are not fully supported.

### A003: Reasonable project size
File snapshots and artifact collection assume projects with up to ~100,000 files. Very large monorepos may need custom ignore patterns.

### A004: UTF-8 preference with safe fallback
Logs are decoded as UTF-8 with replacement characters for non-UTF-8 bytes. Binary artifacts are stored as-is.
