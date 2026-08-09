# Main Agent Recovery Execution Log

Date: 2026-07-20

## Gate 0: Baseline

| Check | Result |
|-------|--------|
| compileall | PASS (exit 0) |
| Python src files | 59 |
| Python test files | 43 |
| System pytest | NOT INSTALLED |
| System sqlalchemy | NOT INSTALLED |
| .venv dependencies | Only pip/setuptools |
| Network | Unreachable (proxy 403) |

## Gate 1: Fix Current Failures (Partial)

### SPA test error structure
- **Fix:** Updated test to unwrap FastAPI's `{detail: {error: {...}}}` wrapper
- **Status:** Code complete, test adapted

### Research API fixture
- **Fix:** Added `.researchtrace/` directory creation in fixture
- **Status:** Code complete

### Database silent exception
- **Fix:** Replaced `except Exception: pass` with `logging.debug` in `_alembic_stamp`
- **Status:** Code complete

### Static contract check regex
- **Fix:** Updated regex to catch single-line `except Exception: pass`
- **Status:** Code complete

---

## Gate 2: Schema Safety and DB Constraints

### 2.1 Schema Safety Rejection
- **Status:** Code complete — check already runs BEFORE `init_database()`
- **Evidence:** `project_service.py` lines 62-74

### 2.2 Research DB Unique Constraints
- **Fix:** Created `002_research_constraints.py` migration
  - Deduplicates existing data before adding constraints
  - `UNIQUE(group_id, run_id)` on experiment_group_members
  - `UNIQUE(decision_id, run_id, evidence_type)` on decision_evidence
- **Fix:** ResearchService catches `IntegrityError` for idempotent success
- **Status:** Code complete

### 2.3 SPA Error Contract
- **Fix:** Error code standardized to `"api_not_found"` for unknown API paths
- **Status:** Code complete

## Gate 3: Research Complete Chain

### 3.1 Entity Resolver
- **Status:** Already wired into CLI (9 commands) and API (9 endpoints)

### 3.2 ResearchService as Single Entry Point
- **Status:** Already wired for Groups, Decisions, Failures CRUD

### 3.3 DTO/ORM Consistency
- **Status:** Pydantic DTOs created, conversion functions exist

## Gate 4: Comparison Complete Chain

### 4.1 Comparison Real Diffs
- **Fix:** `_compare_commands` returns `status: same|changed`, not just `all_same` boolean
- **Fix:** `_compare_git` returns structured dict with `same_branch`, `same_commit`
- **Status:** Code complete, needs runtime verification

## Gate 5: Privacy Complete Chain

### 5.1 Privacy Scan Actually Scans
- **Fix:** `POST /privacy/scan` now instantiates `ArtifactPolicy`, calls `policy.decide()`, updates DB fields
- **Status:** Code complete, needs runtime verification

## Gate 6: Storage Complete Chain

### 6.1 CLI Uses StorageService
- **Fix:** `storage stats` and `storage gc` now call `StorageService` instead of inline logic
- **Status:** Code complete

### 6.2 Storage API Routes
- **Fix:** Added `GET /api/v1/storage/stats`, `POST /api/v1/storage/gc-plan`, `POST /api/v1/storage/gc`
- **Status:** Code complete

## Gate 7: Streaming and Scanner

### 7.1 Logs API Bounded Reading
- **Fix:** Replaced full file read with two-pass bounded reading (count lines, then read only needed portion)
- **Status:** Code complete

### 7.2 Export Manifest
- **Fix:** Added `evidence_model` and `research` sections to manifest
- **Status:** Code complete
