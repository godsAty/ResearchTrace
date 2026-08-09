# Changelog

## 0.1.0 (Initial Release)

### Features

- **Project initialization** (`rtrace init`): Automatic project setup with SQLite database, object store, and configuration
- **Experiment capture** (`rtrace run`): Zero-intrusion command wrapper capturing Git state, environment, file changes, logs, and metrics
- **Run listing** (`rtrace list`): Filter by status, tag, date with Rich table or JSON output
- **Run detail** (`rtrace show`): Complete run information including provenance, metrics, artifacts, and notes
- **Run comparison** (`rtrace compare`): Side-by-side comparison of 2-4 runs
- **Research notes** (`rtrace note`): Mutable annotations (observation, conclusion, failure_reason, next_step, general)
- **Tags** (`rtrace tag`): Experiment grouping and filtering
- **Weekly reports** (`rtrace report weekly`): Deterministic reports in markdown, HTML, or JSON
- **Run export** (`rtrace export`): Self-contained zip bundles with metadata and checksums
- **Replay** (`rtrace replay`): Re-execute previous commands with dry-run support
- **Health diagnostics** (`rtrace doctor`): Project health checks with optional repair
- **Web interface** (`rtrace open`): Local React dashboard with timeline, run details, comparison, and reports
- **Metric extraction**: Explicit protocol, generic log, JSON artifact, and CSV extractors
- **Plugin system**: Extensible metric extractor registry
- **Secret redaction**: Automatic detection and removal of common secret patterns
- **Cross-platform design**: Windows source checkout verified; Linux and macOS runtime verification pending
- **Internationalization**: English and Simplified Chinese UI
- **Themes**: Light, dark, and system theme support
