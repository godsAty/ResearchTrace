# Thirteenth Session Decisions

Date: 2026-07-22

## Decision 1: Frontend API Client Must Match Backend HTTP Contract

**Context**: Four write operations in `web/src/api/client.ts` were using incorrect HTTP methods or missing JSON bodies:
- `scanPrivacy` was GET with query parameter instead of POST with JSON body
- `runGcDryRun` was GET instead of POST
- `runGc` was GET instead of POST with `{ confirm: true }` body
- `runVacuum` was already correct (POST with confirm)

**Decision**: All state-mutating API calls must use the correct HTTP verb (POST for create/action, PATCH for update, DELETE for removal) and send JSON bodies where the backend expects them. The `request<T>()` helper already sets `Content-Type: application/json`, so POST/PUT/PATCH calls must always include `body: JSON.stringify(...)`.

**Rationale**: GET requests for write operations cause silent failures when proxied through caches, CDNs, or browser prefetch. Frontend-backend contract drift is a recurring source of production bugs.

## Decision 2: Product Status Documentation Must Reflect Real File Counts

**Context**: `PRODUCT_STATUS.json` had stale numbers from the fourteenth session (55 src files, 41 test files, 37 endpoints, etc.).

**Decision**: Update to accurate counts: 61 Python src files, 44 test files, 40+ CLI commands, 40+ API endpoints, 20 database tables, 395 collected tests (392 passed, 3 failed).

**Rationale**: Inaccurate status documentation leads to wrong planning assumptions. Ground truth numbers are essential for assessing release readiness.

## Decision 3: Module Status Should Reflect Actual Integration Depth

**Context**: Several modules had prototype status but were actually deeper integrated (storage, streaming logs, scanner index, compare, research).

**Decision**: Promote module statuses to reflect real wiring:
- Storage: prototype -> backend_integrated (5 API endpoints + 5 CLI commands)
- Streaming Logs: not_started -> backend_integrated (temp file persistence, bounded tail)
- Scanner Index: backend_integrated with schema_version + project_root format
- Compare: prototype -> backend_integrated (full 14-field DTO)
- Artifact Privacy: backend_integrated -> product_integrated (scan runs policy, export gate)
- Metric Protocol: product_integrated (evidence-preserving dedup)
- Research Features: backend_integrated (full CRUD via ResearchService + EntityResolver)

**Rationale**: Undervaluing completed work hides what is actually done and wastes future effort re-auditing modules that are already integrated.

## Decision 4: Privacy Scan Endpoint Must Actually Run Policy

**Context**: The `/privacy/scan` endpoint previously returned empty results. It now actually runs `ArtifactPolicy` against artifacts for a run.

**Decision**: The privacy scan frontend method posts `{ run_id: runId }` to trigger a real scan. The export gate blocks secrets at export time. This is a security-critical path that must not be bypassed.

**Rationale**: A privacy scanner that returns empty results gives false confidence. Real policy execution is the only way to catch secrets in artifacts.
