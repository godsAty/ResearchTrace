# Architecture Guide

This document describes the system architecture of ResearchTrace, including module boundaries, data flow, storage design, and security boundaries.

## System Overview

ResearchTrace follows a layered architecture with clean separation between the user interface, application logic, domain models, and infrastructure.

```mermaid
graph TB
    subgraph "User Interface Layer"
        CLI[CLI<br/>Typer]
        API[API<br/>FastAPI]
        WEB[Web UI<br/>React + TypeScript]
    end

    subgraph "Application Services"
        CS[Capture Service]
        RS[Run Service]
        MS[Metric Service]
        RPS[Report Service]
        EXS[Export Service]
        RLS[Replay Service]
    end

    subgraph "Domain Models"
        RM[Run]
        ART[Artifact]
        MET[Metric]
        NOTE[Note]
        TAG[Tag]
    end

    subgraph "Infrastructure"
        DB[(SQLite<br/>SQLAlchemy)]
        OBJ[Object Store<br/>Content-Addressed]
        GIT[Git Collector]
        ENV[Env Collector]
        FS[FS Collector]
        PROC[Process Collector]
        RES[Resource Monitor]
        SEC[Redaction Engine]
    end

    subgraph "Plugin System"
        MR[Metric Extractor Registry]
        EP[Explicit Protocol]
        JL[JSON Log]
        CSV[CSV Extractor]
        GL[Generic Log]
    end

    CLI --> CS
    CLI --> RS
    API --> RS
    API --> CS
    WEB --> API

    CS --> GIT
    CS --> ENV
    CS --> FS
    CS --> PROC
    CS --> RES
    CS --> SEC

    RS --> RM
    CS --> RM
    MS --> MET
    RPS --> RM
    EXS --> RM
    RLS --> RM

    RM --> DB
    ART --> OBJ
    MET --> DB
    NOTE --> DB
    TAG --> DB

    MS --> MR
    MR --> EP
    MR --> JL
    MR --> CSV
    MR --> GL
```

## Layer Details

### User Interface Layer

The user interface consists of three entry points that share the same application services:

**CLI (`src/researchtrace/cli/`)**
- Built with [Typer](https://typer.tiangolo.com/)
- Provides `rtrace` commands: `init`, `run`, `list`, `show`, `compare`, `note`, `tag`, `report`, `export`, `replay`, `doctor`, `open`
- Handles argument parsing, output formatting (Rich tables and JSON), and error presentation
- Delegates all business logic to application services

**API (`src/researchtrace/api/`)**
- Built with [FastAPI](https://fastapi.tiangolo.com/) and Pydantic models
- Serves as the backend for the web UI
- Endpoints mirror CLI functionality: runs, metrics, notes, tags, reports, comparison, replay
- Runs on localhost only (no external network binding by default)

**Web UI (`web/`)**
- Built with React, TypeScript, and Vite
- Communicates with the FastAPI backend
- Features: timeline view, run details, side-by-side comparison, weekly reports, theme switching
- Supports English and Simplified Chinese localization

### Application Services

Application services orchestrate domain logic and coordinate between the UI layer and infrastructure:

**Capture Service**: Manages the full lifecycle of running an experiment — setting up collectors, executing the command, gathering provenance data, and persisting results.

**Run Service**: CRUD operations for runs, including filtering, searching, and status management.

**Metric Service**: Orchestrates metric extraction from captured artifacts and logs using the plugin registry.

**Report Service**: Generates deterministic weekly reports in Markdown, HTML, or JSON format.

**Export Service**: Creates self-contained zip bundles containing run metadata, artifacts, and checksums.

**Replay Service**: Reconstructs previous experiment commands and supports dry-run mode for verification.

### Domain Models

Domain models represent the core business entities. They are persistence-agnostic and contain business rules:

- **Run**: The central entity representing an experiment execution. Contains command, timing, status, and references to all associated data.
- **Artifact**: A file or data object captured during a run. Stored in the content-addressed object store.
- **Metric**: A named numeric value extracted from a run's output, with optional step/epoch context.
- **Note**: A mutable annotation attached to a run (observation, conclusion, failure reason, etc.).
- **Tag**: A label for grouping and filtering runs.

### Infrastructure

**Database**: SQLAlchemy 2.x ORM with SQLite backend. Provides repository implementations for all domain models.

**Object Store**: Content-addressed filesystem storage for artifacts. Uses SHA-256 hashing to enable deduplication — identical files are stored only once regardless of which run produced them.

**Collectors**: Modular components that gather specific types of provenance data:
- `GitCollector`: Current commit, branch, dirty state, remote URLs (with credential stripping)
- `EnvCollector`: Environment variable names and safe values
- `FSCollector`: File snapshots before and after the run, computing added/modified/deleted sets
- `ProcessCollector`: Command execution, stdout/stderr capture, exit code, PID tracking
- `ResourceMonitor`: CPU, memory, and GPU utilization sampled during execution

**Redaction Engine**: Pattern-based secret detection and removal from logs and metadata before storage.

## Capture Flow

When a user runs `rtrace run -- <command>`, the following sequence occurs:

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant CaptureService
    participant Collectors
    participant Redactor
    participant Storage

    User->>CLI: rtrace run -- python train.py
    CLI->>CaptureService: start_capture(command)

    CaptureService->>Collectors: collect_pre_run()
    Note over Collectors: Git state, env vars,<br/>file snapshot (before)

    CaptureService->>CaptureService: execute_command()
    Note over CaptureService: Spawn process,<br/>start resource monitor,<br/>capture stdout/stderr

    CaptureService->>Collectors: collect_post_run()
    Note over Collectors: File snapshot (after),<br/>stop resource monitor

    CaptureService->>CaptureService: compute_diffs()
    Note over CaptureService: File changes,<br/>artifact detection

    CaptureService->>Redactor: redact(logs, metadata)
    Note over Redactor: Strip secrets from<br/>logs and env values

    CaptureService->>Storage: persist_run()
    Note over Storage: Save to SQLite,<br/>store artifacts in<br/>object store

    Storage-->>CLI: run_id
    CLI-->>User: Display run summary
```

### Step-by-Step

1. **Pre-run collection**: Capture the current Git state (commit hash, branch, dirty files), environment variable names, and a snapshot of the project filesystem (file paths and content hashes).

2. **Command execution**: Spawn the user's command as a subprocess with `shell=False`. Start the resource monitor to sample CPU/memory/GPU at regular intervals. Capture stdout and stderr streams.

3. **Post-run collection**: Take a second filesystem snapshot. Stop the resource monitor. Record the process exit code and wall-clock duration.

4. **Diff computation**: Compare pre- and post-run filesystem snapshots to identify added, modified, and deleted files. New or changed files are candidates for artifact storage.

5. **Redaction**: Pass all captured logs and metadata through the redaction engine, which strips patterns matching API keys, tokens, passwords, and other secret formats.

6. **Metric extraction**: Run all registered metric extractors against the captured artifacts and logs. Extractors look for the `RTRACE_METRIC` protocol in stdout, JSON files, CSV files, and structured log entries.

7. **Persistence**: Save the run record, metrics, and metadata to SQLite. Store artifact content in the content-addressed object store, deduplicating by content hash.

## Storage Design

### SQLite Database

The SQLite database stores all metadata:

- Run records (command, timing, status, provenance)
- Metrics (name, value, step, source)
- Notes (type, content, timestamps)
- Tags (name, run associations)
- File change records (path, change type, content hash)

SQLAlchemy 2.x provides the ORM layer with async support for the API.

### Content-Addressed Object Store

Artifacts are stored in a filesystem-based object store:

```
.researchtrace/
  store/
    ab/
      ab1234...cd  (content hash -> file content)
    ef/
      ef5678...90
```

Each file's SHA-256 hash determines its storage path. This provides:
- **Deduplication**: Identical files across runs are stored only once
- **Integrity**: Content can be verified by recomputing the hash
- **Portability**: The store is a plain directory structure with no database dependencies

## Plugin System

The metric extraction system uses a plugin architecture:

```python
class MetricExtractor(ABC):
    """Base interface for metric extractors."""

    @abstractmethod
    def can_extract(self, source: Path, content: bytes) -> bool:
        """Return True if this extractor can handle the given source."""
        ...

    @abstractmethod
    def extract(self, source: Path, content: bytes) -> list[Metric]:
        """Extract metrics from the source."""
        ...
```

**Built-in extractors:**

| Extractor | Source | Description |
|-----------|--------|-------------|
| `ExplicitProtocolExtractor` | stdout | Parses `RTRACE_METRIC\|name\|value\|step` lines |
| `GenericLogExtractor` | stdout/logs | Regex-based extraction of `key=value` and `key: value` patterns |
| `JsonArtifactExtractor` | `.json` files | Reads metric values from JSON artifacts |
| `CsvExtractor` | `.csv` files | Extracts final-row or specified-column metrics from CSV files |

**Registration**: Plugins are registered via Python entry points under the `researchtrace.metrics.extractors` group. Users can install third-party extractors as standard Python packages.

## Security Boundaries

### Trust Boundaries

```
User's Machine (Trusted)
    |
    +-- CLI (trusted, direct invocation)
    +-- API + Web UI (localhost only, untrusted input via web forms)
    |
    +-- Captured Data (semi-trusted, may contain secrets)
    |       |
    |       +-- Redaction Engine (sanitization boundary)
    |               |
    |               +-- Persisted Data (sanitized)
    |
    +-- Export Bundles (may be shared externally)
            |
            +-- Manual review recommended before sharing
```

### Key Security Properties

1. **No network access**: The API binds to localhost only. No telemetry or external calls.
2. **No arbitrary execution via web**: The web UI cannot trigger command execution. Replay commands are displayed for copy-paste only.
3. **Process isolation**: User commands run with `shell=False` to prevent argument injection.
4. **Path safety**: Symlinks are not followed by default. Files outside the project root are not accessed.
5. **Secret redaction**: Logs are sanitized before storage. Environment variable values for known-secret patterns are redacted.
6. **Credential stripping**: Git remote URLs have credentials removed before storage.

## Cross-Platform Considerations

ResearchTrace targets Windows, macOS, and Linux:

- **Path handling**: Uses `pathlib.Path` throughout. No hardcoded separators.
- **Process management**: Platform-specific signal handling (SIGTERM on Unix, CTRL_C_EVENT on Windows).
- **File watching**: Pre/post snapshots via directory walking (no filesystem watcher dependency).
- **GPU monitoring**: Optional `nvidia-smi` integration; gracefully degrades when unavailable.
- **SQLite**: Works identically across platforms with WAL mode for better concurrency.
