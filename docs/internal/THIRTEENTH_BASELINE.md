# Thirteenth Baseline — ResearchTrace

Date: 2026-07-17

## Test Results (auditor measured)

| Metric | Value |
|--------|-------|
| Collected | 394 |
| Passed | 392 |
| Failed | 1 |
| Skipped | 1 |
| Duration | 415.14s |
| Exit code | 1 |

## Single Failure

`TestArtifactPolicy.test_research_artifact_verbatim` — legitimate PNG classified as BINARY → metadata_only. Root cause: scanner binary detection blocks all NUL-containing files including recognized research formats.

## POSITIVES Confirmed by Auditor

- MetricSeries/MetricPoint/MetricEvidence tables exist and are written to
- CLI show --json returns metric_series
- CLI compare --json returns series data
- API returns series/point/evidence
- Artifact privacy fields written to DB
- Small text/JSON/CSV secrets detected and blocked
- Default Export blocks detected secrets
- privacy scan, storage stats, storage gc commands exist
- .gitignore and .researchtraceignore integrated
- 3 POSIX ProcessRunner tests now pass

## NEGATIVES Confirmed by Auditor

- Legacy DB upgrade crashes (missing columns)
- PNG/image binary incorrectly blocked
- Doctor auto-abandons without PID check
- Evidence merging not complete (no conflict/evidence grouping)
- Compare still uses legacy metrics dict
- Export Manifest lacks privacy fields
- API doesn't return artifact privacy fields
- Frontend not updated for new features
- No real Alembic migration
- package-lock.json missing
- Real frontend not in wheel

## Environment

Python 3.10.12, uv 0.11.19, Node v22.22.3, npm 10.9.8, git 2.34.1, psutil 7.2.2
Network: unreachable
