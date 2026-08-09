# Data Model

This document describes the domain entities and their relationships in ResearchTrace.

## Entity Relationship Diagram

```mermaid
erDiagram
    Run {
        string id PK
        string command
        datetime started_at
        datetime finished_at
        int duration_ms
        int exit_code
        string status
        string git_commit
        string git_branch
        bool git_dirty
        string git_remote
        string python_version
        string platform
        string hostname
        text stdout
        text stderr
        json resource_usage
        json file_changes
        json env_snapshot
        datetime created_at
    }

    Metric {
        int id PK
        string run_id FK
        string name
        float value
        int step
        string source
        datetime captured_at
    }

    Artifact {
        int id PK
        string run_id FK
        string path
        string content_hash
        int size_bytes
        string artifact_type
        datetime captured_at
    }

    Note {
        int id PK
        string run_id FK
        string note_type
        text content
        datetime created_at
        datetime updated_at
    }

    Tag {
        int id PK
        string name
        datetime created_at
    }

    RunTag {
        string run_id FK
        int tag_id FK
    }

    Run ||--o{ Metric : "has"
    Run ||--o{ Artifact : "has"
    Run ||--o{ Note : "has"
    Run ||--o{ RunTag : "has"
    Tag ||--o{ RunTag : "has"
```

## Entity Descriptions

### Run

The central entity representing a single experiment execution. Each run captures the full provenance needed to understand what was executed, under what conditions, and what happened.

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (PK) | Unique run identifier (short hash) |
| `command` | string | The full command that was executed |
| `started_at` | datetime | When the command started |
| `finished_at` | datetime | When the command finished |
| `duration_ms` | int | Wall-clock duration in milliseconds |
| `exit_code` | int | Process exit code (0 = success) |
| `status` | string | Run status: `running`, `completed`, `failed`, `cancelled` |
| `git_commit` | string | HEAD commit SHA at time of run |
| `git_branch` | string | Current branch name |
| `git_dirty` | bool | Whether the working directory had uncommitted changes |
| `git_remote` | string | Primary remote URL (credentials stripped) |
| `python_version` | string | Python interpreter version |
| `platform` | string | OS platform identifier |
| `hostname` | string | Machine hostname |
| `stdout` | text | Captured standard output (redacted) |
| `stderr` | text | Captured standard error (redacted) |
| `resource_usage` | JSON | CPU, memory, GPU samples over time |
| `file_changes` | JSON | Summary of added/modified/deleted files |
| `env_snapshot` | JSON | Environment variable names and safe values |
| `created_at` | datetime | Record creation timestamp |

### Metric

A named numeric value extracted from a run's output. Metrics enable quantitative comparison between runs.

| Field | Type | Description |
|-------|------|-------------|
| `id` | int (PK) | Auto-incrementing identifier |
| `run_id` | string (FK) | Reference to the parent run |
| `name` | string | Metric name (e.g., `loss`, `accuracy`, `f1_score`) |
| `value` | float | Numeric value |
| `step` | int | Optional step/epoch number (0 if not applicable) |
| `source` | string | Extraction source: `explicit_protocol`, `json`, `csv`, `log`, `plugin` |
| `captured_at` | datetime | When the metric was extracted |

Metrics are extracted by the plugin system from multiple sources:

- **Explicit protocol**: Lines matching `RTRACE_METRIC|name|value|step` in stdout
- **JSON artifacts**: Values from `.json` files produced by the experiment
- **CSV artifacts**: Values from `.csv` files (final row or specified column)
- **Log parsing**: Regex-based extraction of `key=value` patterns from logs
- **Custom plugins**: Any registered `MetricExtractor` implementation

### Artifact

A file captured during a run. Artifacts are stored in the content-addressed object store for deduplication and integrity verification.

| Field | Type | Description |
|-------|------|-------------|
| `id` | int (PK) | Auto-incrementing identifier |
| `run_id` | string (FK) | Reference to the parent run |
| `path` | string | Relative path within the project |
| `content_hash` | string | SHA-256 hash of the file content |
| `size_bytes` | int | File size in bytes |
| `artifact_type` | string | Category: `model`, `checkpoint`, `config`, `data`, `log`, `plot`, `other` |
| `captured_at` | datetime | When the artifact was captured |

Artifacts are detected by file change analysis:
1. A filesystem snapshot is taken before the run
2. A second snapshot is taken after the run
3. New or modified files (by content hash) are captured as artifacts
4. Files matching ignore patterns (e.g., `.git/`, `__pycache__/`, `.env`) are excluded

### Note

A mutable annotation attached to a run. Notes support researcher observations and conclusions.

| Field | Type | Description |
|-------|------|-------------|
| `id` | int (PK) | Auto-incrementing identifier |
| `run_id` | string (FK) | Reference to the parent run |
| `note_type` | string | Type: `observation`, `conclusion`, `failure_reason`, `next_step`, `general` |
| `content` | text | Note content (Markdown supported) |
| `created_at` | datetime | When the note was created |
| `updated_at` | datetime | When the note was last modified |

### Tag

A label for grouping and filtering runs. Tags support hierarchical naming with `/` separators (e.g., `experiment/baseline`, `experiment/ablation`).

| Field | Type | Description |
|-------|------|-------------|
| `id` | int (PK) | Auto-incrementing identifier |
| `name` | string | Tag name (unique) |
| `created_at` | datetime | When the tag was created |

### RunTag (Association)

A many-to-many relationship between runs and tags.

| Field | Type | Description |
|-------|------|-------------|
| `run_id` | string (FK) | Reference to a run |
| `tag_id` | int (FK) | Reference to a tag |

## Resource Usage Schema

The `resource_usage` JSON field on Run stores time-series samples collected during execution:

```json
{
  "samples": [
    {
      "timestamp": 1700000000.0,
      "cpu_percent": 45.2,
      "memory_mb": 1024.5,
      "gpu_utilization": 85.0,
      "gpu_memory_mb": 4096.0
    }
  ],
  "peak_cpu_percent": 98.1,
  "peak_memory_mb": 2048.0,
  "peak_gpu_utilization": 99.0,
  "peak_gpu_memory_mb": 6144.0
}
```

## File Changes Schema

The `file_changes` JSON field on Run stores the computed diff between pre- and post-run filesystem snapshots:

```json
{
  "added": [
    {"path": "output/model.pt", "hash": "abc123...", "size": 1048576}
  ],
  "modified": [
    {"path": "results/metrics.json", "hash": "def456...", "size": 512}
  ],
  "deleted": [
    {"path": "tmp/intermediate.csv"}
  ],
  "total_files_before": 150,
  "total_files_after": 152
}
```

## Environment Snapshot Schema

The `env_snapshot` JSON field stores environment variable information with security in mind:

```json
{
  "variable_names": ["PATH", "HOME", "CUDA_VISIBLE_DEVICES", "OPENAI_API_KEY"],
  "safe_values": {
    "PATH": "/usr/local/bin:/usr/bin",
    "PYTHONPATH": "/home/user/project",
    "CUDA_VISIBLE_DEVICES": "0"
  },
  "total_variables": 45
}
```

Only variable names are stored by default. Values are only stored for a configurable allowlist of known-safe variables (PATH, PYTHONPATH, HOME, CUDA_VISIBLE_DEVICES, etc.).

## Database Configuration

- **Engine**: SQLite with WAL (Write-Ahead Logging) mode
- **Location**: `.researchtrace/researchtrace.db` within the project directory
- **Migrations**: Managed by Alembic
- **ORM**: SQLAlchemy 2.x with mapped columns
