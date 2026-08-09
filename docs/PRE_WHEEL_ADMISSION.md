# ResearchTrace Pre-Wheel admission

Checkpoint date: 2026-07-29

This is the current security-and-delivery consistency checkpoint. It does not
build or verify a wheel and does not authorize entering the Wheel phase.

## Admission matrix

| Gate | Current evidence | Result |
|---|---|---|
| Local-agent cleanup | `.claude` absent and excluded | Pass |
| Historical records | Retained locally; excluded from public source delivery | Pass |
| CI configuration | Windows, Python 3.13, Node 22 workflow parses and all referenced paths exist | Static pass; runtime not verified |
| npm lock | npm 11.12.1 official-registry resolution; lockfile v3; 483 package entries; integrity complete | Pass |
| Clean frontend install | External `npm ci`; project `web/node_modules` absent | Pass |
| Frontend regression | 16 files, 126 tests; typecheck/build exit 0; lint 0 errors and 36 warnings | Pass |
| React Router | 6.30.4 upgraded to 7.18.1; declarative compatibility tests 5/5 | Conditional Pre-Wheel risk acceptance; 7.18.1 remains in the known advisory range |
| Production npm audit | 0 critical, 2 high, 0 moderate, 0 low | Findings are limited to an unused unstable-RSC surface; not a risk-free release finding |
| Development npm audit | 1 critical, 15 high, 2 moderate, 0 low | Recorded non-runtime build/CI risk; breaking upgrades deferred |
| `user-event` classification | Present only in `devDependencies`; absent as a production direct dependency | Pass |
| Python declaration | `requires-python = ">=3.10,<3.14"` | Pass |
| Python lock consistency | uv 0.12.0 resolved 64 packages; `uv lock --check` exit 0; lock declares `>=3.10, <3.14` | Pass |
| Dictionaries | English 347, Chinese 347; identical sets; no empty/non-string values or placeholder differences | Pass |
| Wheel content static preflight | Package root, formal SPA, and Python resources present | Pass; wheel not built |
| Alembic packaging preflight | Migrations 001–005 are package-internal and runtime lookup is package-relative | Pass |
| Windows backend | 721 passed, 23 skipped, 1 warning | Pass |
| Compile/import/contracts | compileall exit 0; imports 25/25; contracts 17/17 | Pass |
| Export Journey | 13/13; temporary archive/project removed | Pass |
| Source-checkout Journey | 95 passed, 1 explicit skip, 0 failed/blocked | Pass |
| Formal SPA | Current JS/CSS exist; both languages present; stale bundle and `vite.svg` absent | Pass |
| Final cleanup | No caches, pyc, node_modules, venvs, test archives, or old bundle | Pass |

## React Router advisory disposition

`npm audit --omit=dev` reports GHSA-qwww-vcr4-c8h2 against
`react-router`/`react-router-dom` 7.18.1, which remains within the known
advisory's affected version range. The advisory affects unstable RSC APIs.
ResearchTrace imports `BrowserRouter`, `Navigate`, `NavLink`, `Route`, `Routes`,
`useNavigate`, and `useParams`; it does not use the affected unstable RSC API,
and no RSC marker is present in frontend source or the formal bundle.

The patched `react-router` 8.3.0 requires Node `>=22.22.0`, React and React DOM
`>=19.2.7`, and has no matching `react-router-dom@8.3.0` package. Moving to that
line therefore requires a separately reviewed breaking migration. No React
Router 8 or React 19 breaking migration is performed at this checkpoint. The
finding is accepted only as a conditional risk for the Pre-Wheel technical
validation stage because the affected API is not used. This does not mean that
a formal release is risk-free, and `release_ready=false` remains mandatory.

## Current decision

```text
security_delivery_closure_status=completed
source_archive_hygiene=codex_reported_true
ci_delivery_consistency=codex_reported_true
frontend_production_dependency_security_gate=codex_reported_conditional_risk_acceptance_for_pre_wheel
dependency_metadata_consistency=codex_reported_true
wheel_content_preflight=codex_reported_true
windows_source_checkout_gate=codex_reported_true
clean_source_tree=true
acl_cleanup_blocked=false
generated_cleanup_blocked_by_acl=false
uv_lock_verified=true
dependency_lock_blocked_by_external_authorization=false
wheel_phase_candidate=codex_reported_true
feature_freeze=true

wheel_verified=false
installed_wheel_verified=false
frontend_browser_journey_verified=false
cross_platform_verified=false
release_ready=false
ci_runtime_verified=false
```

The temporary uv tool and its external cache were deleted after validation.
Wheel, installed-wheel, browser, POSIX, Linux, macOS, cross-platform, CI
runtime, and release readiness remain separate future work.
