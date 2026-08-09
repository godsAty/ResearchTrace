# ResearchTrace Thirteenth Product Map

Date: 2026-07-17
Status: Post-twelfth-phase — granular per-module audit

Status labels: Not started | Prototype | Backend integrated | Product integrated | Basically verified | Deferred hardening

---

## Core Capture

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Product integrated | runs, git_snapshots, environment_snapshots |
| Repository | Product integrated | RunRepository, full CRUD |
| Service | Product integrated | RunService write-through to Evidence Model |
| CLI | Product integrated | `rtrace run`, `rtrace list`, `rtrace show` |
| API | Product integrated | /api/v1/runs pagination, status/tag filter |
| Web | Prototype | Source only, no packaged frontend |
| Export | Product integrated | ZIP bundle, manifest, checksums |
| Tests | Basically verified | 392/394 passing |
| Docs | Product integrated | CLI help, man pages |

---

## Evidence Model v2

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Backend integrated | metric_series, metric_points, metric_evidence tables |
| Repository | Backend integrated | MetricSeriesRepo, MetricPointRepo, MetricEvidenceRepo |
| Service | Backend integrated | RunService write-through on metric extraction |
| CLI | Backend integrated | `show --json` returns metric_series, `compare --json` returns series data |
| API | Backend integrated | /api/v1/runs/{id}/metrics returns series/point/evidence |
| Web | Not started | Frontend not updated for series display |
| Export | Prototype | Manifest lacks privacy fields for evidence |
| Tests | Basically verified | Write-through tests pass |
| Docs | Prototype | Internal docs only |

---

## Artifact Privacy

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Backend integrated | privacy fields on artifacts table |
| Repository | Backend integrated | ArtifactRepository reads/writes privacy columns |
| Service | Product integrated | ArtifactPolicy, Scanner, fail-closed classification |
| CLI | Product integrated | `privacy scan --json`, `export --allow-sensitive` |
| API | Prototype | Does not return artifact privacy fields |
| Web | Not started | No privacy UI |
| Export | Product integrated | Default export blocks detected secrets |
| Tests | Basically verified | 1 failure: PNG binary detection bug |
| Docs | Prototype | Internal docs only |

---

## Compare

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Prototype | Uses legacy metrics dict, not Evidence Model |
| Repository | Prototype | ComparisonService reads flat metrics table |
| Service | Deferred hardening | Dict merge only, no series-based delta |
| CLI | Product integrated | `compare --json` returns series data alongside |
| API | Product integrated | /api/v1/compare endpoint works |
| Web | Prototype | Source only |
| Export | Not started | No compare export |
| Tests | Basically verified | Basic comparison tests pass |
| Docs | Prototype | CLI help present |

---

## .gitignore / .researchtraceignore Integration

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | N/A | No DB representation needed |
| Repository | N/A | |
| Service | Product integrated | Scanner parses both ignore files |
| CLI | Product integrated | Implicit during run capture |
| API | N/A | |
| Web | N/A | |
| Export | N/A | |
| Tests | Basically verified | Ignore-file tests pass |
| Docs | Product integrated | Documented in init flow |

---

## Storage Management

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Backend integrated | Object store content-addressed, dedup |
| Repository | Product integrated | StorageRepo for stats and gc |
| Service | Product integrated | `storage stats`, `storage gc` |
| CLI | Product integrated | `rtrace storage stats --json`, `rtrace storage gc --dry-run` |
| API | Backend integrated | Data available via CLI, no dedicated API endpoint |
| Web | Not started | No storage management UI |
| Export | N/A | |
| Tests | Basically verified | Storage tests pass |
| Docs | Prototype | CLI help present |

---

## Doctor

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Product integrated | SQLite datetime fix applied |
| Repository | Product integrated | |
| Service | Deferred hardening | Auto-abandons without owner_pid liveness check |
| CLI | Product integrated | `doctor --repair --json` |
| API | Backend integrated | Data available via CLI |
| Web | Not started | No doctor page |
| Export | N/A | |
| Tests | Basically verified | Doctor tests pass |
| Docs | Prototype | CLI help present |

---

## Weekly Report

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Product integrated | reports table |
| Repository | Product integrated | ReportRepo |
| Service | Product integrated | Markdown/HTML/JSON output |
| CLI | Product integrated | `report weekly --from --to --format --output --tag` |
| API | Product integrated | /api/v1/reports/weekly |
| Web | Prototype | Source only |
| Export | Prototype | Report export via export command |
| Tests | Basically verified | Report tests pass |
| Docs | Prototype | CLI help present |

---

## Notes & Tags

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Product integrated | notes, tags, run_tags tables |
| Repository | Product integrated | NoteRepo, TagRepo |
| Service | Product integrated | Full CRUD |
| CLI | Product integrated | `note add/list/edit/delete`, `tag add/remove/list` |
| API | Product integrated | POST/PATCH/DELETE endpoints |
| Web | Prototype | Source only |
| Export | N/A | |
| Tests | Basically verified | Note/tag tests pass |
| Docs | Product integrated | CLI help present |

---

## Init & Config

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Product integrated | Config name reconciliation |
| Repository | Product integrated | ProjectService |
| Service | Product integrated | Init + reconciliation |
| CLI | Product integrated | `rtrace init` |
| API | Product integrated | /api/v1/project |
| Web | Prototype | Source only |
| Export | N/A | |
| Tests | Basically verified | Init tests pass |
| Docs | Product integrated | CLI help, setup docs |

---

## Export

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Backend integrated | ZIP bundle, manifest |
| Repository | Product integrated | ExportRepo |
| Service | Product integrated | Privacy gate, --allow-sensitive |
| CLI | Product integrated | `rtrace export --allow-sensitive --output` |
| API | Backend integrated | Data available via CLI |
| Web | Not started | No export UI |
| Export | Deferred hardening | Manifest lacks privacy fields |
| Tests | Basically verified | Export tests pass |
| Docs | Prototype | CLI help present |

---

## Streaming Logs

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Prototype | In-memory double-buffered |
| Repository | Prototype | |
| Service | Prototype | Full content in memory |
| CLI | Prototype | Logs captured during run |
| API | Prototype | Returns full log at once |
| Web | Prototype | Source only |
| Export | N/A | |
| Tests | Prototype | Basic log tests |
| Docs | Not started | |

---

## Scanner Index

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Not started | No persistent index |
| Repository | Not started | |
| Service | Prototype | Full os.walk each snapshot |
| CLI | N/A | |
| API | N/A | |
| Web | N/A | |
| Export | N/A | |
| Tests | N/A | |
| Docs | Not started | |

---

## Alembic Migrations

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | Not started | Placeholder only |
| Repository | N/A | |
| Service | Not started | Base.metadata.create_all() only |
| CLI | N/A | |
| API | N/A | |
| Web | N/A | |
| Export | N/A | |
| Tests | Not started | |
| Docs | Not started | |

---

## Frontend

| Dimension | Status | Notes |
|-----------|--------|-------|
| Data model | N/A | |
| Repository | N/A | |
| Service | N/A | |
| CLI | N/A | `rtrace open` serves built frontend |
| API | N/A | |
| Web | Prototype | 5 pages, 12 components (source only) |
| Export | N/A | |
| Tests | Prototype | 8 frontend tests (source only) |
| Docs | Not started | |

---

## Build & Release

| Item | Status | Notes |
|------|--------|-------|
| pyproject.toml | Basically verified | |
| wheel build | Basically verified | Placeholder frontend only |
| package-lock.json | Not started | Missing |
| uv.lock | Not started | Missing |
| Real frontend in wheel | Not started | |
| CI workflow | Prototype | Exists but incomplete |
| Release verifier | Basically verified | Codex version present |
| Installed-wheel test | Deferred hardening | Blocked by missing frontend |

---

## Test Summary

| Metric | Value |
|--------|-------|
| Total collected | 394 |
| Passed | 392 |
| Failed | 1 (PNG binary detection) |
| Skipped | 1 |
| Coverage | ~70% |
| Duration | 415.14s |
