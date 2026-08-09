# ResearchTrace Product Map

Date: 2026-07-16
Status: Phase 0 — Product-wide completion

## CLI Commands

| Command | Status | Notes |
|---------|--------|-------|
| `rtrace init` | Integrated | Reconciliation partially complete |
| `rtrace run` | Integrated | Core capture works, exit codes correct |
| `rtrace list` | Integrated | JSON + table, filters work |
| `rtrace show` | Integrated | Full detail with --json |
| `rtrace compare` | Integrated | 2-4 runs, basic metric comparison |
| `rtrace replay` | Integrated | Dry-run + execute, links to original |
| `rtrace export` | Integrated | ZIP bundle, manifest, checksums |
| `rtrace doctor` | Integrated | Checks DB, git, python, static assets |
| `rtrace open` | Integrated | FastAPI + static, SPA fallback |
| `rtrace note add/list/edit/delete` | Integrated | |
| `rtrace tag add/remove/list` | Integrated | |
| `rtrace report weekly` | Integrated | Markdown/HTML/JSON |
| `rtrace privacy scan` | Not started | |
| `rtrace privacy explain` | Not started | |
| `rtrace export verify` | Not started | |
| `rtrace storage stats` | Not started | |
| `rtrace storage gc` | Not started | |
| `rtrace storage vacuum` | Not started | |

## API Endpoints

| Endpoint | Status | Notes |
|----------|--------|-------|
| GET /api/v1/health | Verified | |
| GET /api/v1/project | Integrated | |
| GET /api/v1/runs | Integrated | Pagination, status/tag filter, total fixed |
| GET /api/v1/runs/{id} | Integrated | Full detail |
| GET /api/v1/runs/{id}/metrics | Integrated | |
| GET /api/v1/runs/{id}/artifacts | Integrated | |
| GET /api/v1/runs/{id}/files | Integrated | |
| GET /api/v1/runs/{id}/logs/{stream} | Integrated | |
| GET /api/v1/compare | Integrated | |
| GET /api/v1/reports/weekly | Integrated | |
| POST /api/v1/runs/{id}/notes | Integrated | |
| PATCH /api/v1/notes/{id} | Integrated | |
| DELETE /api/v1/notes/{id} | Integrated | |
| POST /api/v1/runs/{id}/tags | Integrated | |
| DELETE /api/v1/runs/{id}/tags/{tag} | Integrated | |
| GET /api/v1/settings | Integrated | |
| GET /api/v1/artifacts/{id}/content | Integrated | |
| GET /api/v1/artifacts/{id}/download | Integrated | |

## Database Tables

| Table | Status | Notes |
|-------|--------|-------|
| projects | Integrated | Singleton per runtime |
| runs | Integrated | Lifecycle fields pending |
| git_snapshots | Integrated | Snapshot dedup pending |
| environment_snapshots | Integrated | Snapshot dedup pending |
| metrics | Integrated | Legacy table, v2 pending |
| artifacts | Integrated | Privacy fields pending |
| run_artifacts | Integrated | |
| file_changes | Integrated | |
| notes | Integrated | |
| tags | Integrated | |
| run_tags | Integrated | |
| reports | Integrated | |
| metric_series | Not started | Evidence Model v2 |
| metric_points | Not started | Evidence Model v2 |
| metric_evidence | Not started | Evidence Model v2 |

## Services

| Service | Status | Notes |
|---------|--------|-------|
| ProjectService | Integrated | Init + reconciliation |
| RunService | Integrated | Full capture lifecycle |
| DoctorService | Integrated | SQLite datetime fix applied |
| ExportService | Integrated | Manifest, checksums |
| ArtifactPolicy | Integrated | Fail-closed, secret scanning |
| RunResolver | Verified | Codex fix, SQL escape |
| ComparisonService | Prototype | Only dict merge, no real delta |
| WeeklyReport | Integrated | Ordering fix needed |

## Frontend Pages

| Page | Status | Notes |
|------|--------|-------|
| Dashboard | Source only | Filtering, timeline |
| Run Detail | Source only | 7 tabs |
| Compare | Source only | Basic table |
| Reports | Source only | Markdown display |
| Settings | Source only | Config display |
| Doctor | Not started | |
| Storage | Not started | |
| Privacy | Not started | |

## Build & Release

| Item | Status |
|------|--------|
| pyproject.toml | Done |
| wheel build | Works (placeholder frontend) |
| package-lock.json | Missing |
| uv.lock | Missing |
| Real frontend in wheel | Not done |
| CI workflow | Exists but incomplete |
| Release verifier | Codex version present |
| Installed-wheel test | Blocked by missing frontend |

## Tests

| Type | Count | Status |
|------|-------|--------|
| Unit tests | ~290 | Most pass |
| Integration tests | ~60 | Most pass |
| Process tests | ~11 | 3 POSIX failures (deferred to hardening) |
| Frontend tests | 8 | Source only |
| E2E/Playwright | 0 | Not started |
| Coverage | 70% | Target 80% |
