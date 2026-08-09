# Privacy Policy

This document describes ResearchTrace's privacy design, what data is recorded, what is excluded, and how to manage your data.

## Core Principles

1. **Local-first**: All data stays on your machine by default. ResearchTrace never transmits data to external servers.
2. **No telemetry**: ResearchTrace does not include any telemetry, analytics, crash reporting, or usage tracking.
3. **No accounts**: No user registration, authentication, or cloud services are required.

## 1. What Is Recorded

When you run an experiment with ResearchTrace, the following data is captured and stored locally in `.researchtrace/`:

### Always Recorded

| Data | Description | Storage |
|------|-------------|---------|
| Command | The full command you executed | SQLite |
| Timing | Start time, end time, duration | SQLite |
| Exit code | Process exit status | SQLite |
| Git commit | HEAD SHA at time of run | SQLite |
| Git branch | Current branch name | SQLite |
| Git dirty state | Whether working directory has uncommitted changes | SQLite |
| Git remote URL | Primary remote URL (credentials stripped) | SQLite |
| Python version | Interpreter version | SQLite |
| Platform | OS name and version | SQLite |
| Architecture | Machine architecture | SQLite |
| Hostname | Machine hostname (hashed) | SQLite |
| Stdout/Stderr | Command output (redacted before storage) | SQLite |
| Git diff | Working tree diff (redacted before storage) | SQLite |
| File changes | Paths of added/modified/deleted files | SQLite |
| Content fingerprints | Hashes of changed files | SQLite |
| Installed packages | pip/freeze output | SQLite |
| Resource usage | CPU, memory, GPU utilization samples | SQLite |

### Conditionally Recorded

| Data | Condition | Notes |
|------|-----------|-------|
| Environment values | Only for allowlisted variables | PATH, PYTHONPATH, HOME, CUDA_VISIBLE_DEVICES, etc. |
| Artifact content | Files changed during the run | Stored in content-addressed object store |
| Metric values | Extracted from output or artifacts | Via metric extraction |
| Filesystem snapshot | File paths, sizes, hashes during capture | `.env` file metadata (hash, size) may be recorded; `.env` contents are NOT copied as artifacts |

### Artifact Copy Rules

Files changed during a run are candidates for artifact storage. The following rules apply:

**Included:**
- Files that are new (did not exist before the run)
- Files that were modified (content hash changed)
- Files within the project root directory
- Research artifacts: images (PNG, JPG, etc.), CSV, JSON, model files, text files (.txt, .log)

**Excluded:**
- Files outside the project root
- Symlink targets (symlinks are not followed)
- Files matching patterns configured in `.researchtrace.toml`

**Configurable:**
- Ignore patterns can be added to the `[capture.ignore]` section of `.researchtrace.toml`
- Maximum artifact size can be configured
- Artifact collection can be disabled entirely via configuration

## 2. What Is NOT Recorded

- **Environment variable values** for most variables (only names are stored)
- **Secret environment variables**: Variables with names containing `SECRET`, `KEY`, `TOKEN`, `PASSWORD`, `CREDENTIAL`, or `AUTH` have their names excluded as well
- **Contents of `.env` files**: Not copied as artifacts (though metadata such as hash/size may be recorded during filesystem snapshot)
- **SSH keys**: Never read
- **Credential directories**: `.ssh/`, `.aws/`, `.gcloud/`, `.azure/` are never accessed
- **Network traffic**: No packet capture or request logging
- **Keystrokes**: No input recording
- **Other processes**: Only the launched subprocess is monitored

## 3. What Is Redacted

ResearchTrace applies redaction to the following before storage:

- **Stdout/Stderr**: Command output is redacted for common secret patterns (API keys, tokens, passwords, private keys, database connection strings, bearer tokens) before being written to the database.
- **Git diff**: Working tree diffs are redacted for the same secret patterns before storage.
- **Git remote URL**: Credentials are stripped from remote URLs.

Redacted values are replaced with `[REDACTED:<pattern_type>]`. Redaction is applied before data reaches the database or object store.

## 4. What Is Stored Verbatim

The following data is stored without redaction or secret scanning:

- **Research artifacts**: Images (PNG, JPG, etc.), CSV files, JSON files, model files, and other binary/text research outputs are stored verbatim in the content-addressed object store.
- **Text artifacts**: `.txt` and `.log` files are stored verbatim. No secret scanning is applied to artifact file contents.
- **Export bundles**: Artifact content is included verbatim in export archives.

## 5. Known Limitations

1. **No artifact-level secret scanning**: Artifact file contents (images, CSV, JSON, text files) are not scanned for secrets before storage. If a research artifact contains embedded credentials, they will be stored as-is.

2. **Novel secret formats**: The redaction engine uses pattern matching. Custom or uncommon secret patterns may not be detected in logs or diffs.

3. **Encoded secrets**: Secrets that are base64-encoded, encrypted, or otherwise transformed before appearing in logs may not match redaction patterns.

4. **False negatives are possible**: Always review captured data before sharing export bundles externally.

## 6. Where Data Is Stored

All ResearchTrace data for a project is stored in the `.researchtrace/` directory within that project:

```
your-project/
  .researchtrace/
    researchtrace.db    # SQLite database (metadata, metrics, notes, tags)
    objects/            # Content-addressed object store (artifact content)
  .researchtrace.toml   # Project configuration (ignore patterns, settings)
```

### Data Lifecycle

- Data persists until explicitly deleted
- No automatic garbage collection of artifact content
- The entire `.researchtrace/` directory can be deleted to remove all data

## 7. How to Delete Data

### Delete All Data

```bash
rm -rf .researchtrace/
```

This permanently removes all ResearchTrace data for the project, including:
- All run records
- All metrics and notes
- All stored artifacts
- All configuration

There is no built-in command to delete individual runs. To remove specific data, delete the entire `.researchtrace/` directory and re-initialize the project.

### Export Before Deletion

To preserve data before deletion, export individual runs or use the weekly report feature to generate summaries.

## 8. Telemetry Policy

ResearchTrace does **not** collect, transmit, or store any telemetry data. Specifically:

- No usage analytics
- No crash reporting
- No feature usage tracking
- No version check pings
- No update notifications that phone home
- No bundled third-party analytics SDKs

The application functions entirely offline. All network requests are initiated explicitly by the user (e.g., `git fetch` in the user's own repository).

## Sharing Data Safely

When sharing ResearchTrace data (e.g., via export bundles or Git commits):

1. **Review logs**: Check stdout/stderr content in the exported run data for any secrets the redactor may have missed
2. **Review artifacts**: Verify that captured files do not contain embedded credentials -- artifacts are stored verbatim with no secret scanning
3. **Use ignore patterns**: Add patterns for files that should never be captured in `.researchtrace.toml`

## Web UI Security

The local web server serves on `localhost` only:

- Binds to `127.0.0.1` (not `0.0.0.0`)
- No authentication required (local access only)
- Cannot execute commands (display-only for replay)
- Can modify notes and tags (not read-only)
- No CORS headers for external origins
