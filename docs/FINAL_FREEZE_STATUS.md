# ResearchTrace Final Freeze Status

**Freeze Date:** 2026-07-28
**Platform:** Windows 10 Home China (10.0.19045)
**Python:** 3.13.2

---

## Statement

**ResearchTrace enters feature freeze status.**

No further major product development is scheduled. This document records the verified state of the system at freeze time.

---

## Backend Test Results

| Metric | Value |
|--------|-------|
| Collected | 736 |
| Passed | 713 |
| Failed | 0 |
| Skipped | 23 |
| Exit code | 0 |
| Duration | 624.60s (10:24) |
| Natural exit | Yes |

Skips are pre-existing (POSIX-specific tests, platform-conditional). No new skips added.

## Frontend Test Results

| Metric | Value |
|--------|-------|
| Test files | 15 passed |
| Tests | 119 passed |
| Failed | 0 |
| Errors | 0 |
| Localization tests | 19 passed |
| Typecheck | PASS (exit 0) |
| Build | PASS (exit 0) |
| Exit code | 0 |
| Natural exit | Yes |

## Chinese UI Localization

| Metric | Value |
|--------|-------|
| Default language | zh-CN (简体中文) |
| Supported languages | zh-CN, en-US |
| Legacy locale migration | en → en-US |
| Invalid locale fallback | zh-CN |
| Language persistence | localStorage (`researchtrace.locale`) |
| Translation keys | 347 per dictionary; key sets and placeholders match |
| Language switcher | Globe icon in sidebar |
| HTML lang attribute | zh-CN → zh-CN; en-US → en |
| Date formatting | Current UI locale via Intl |
| Status formatting | Known API enums translated in display layer only |

**Status:** Simplified Chinese interface implemented and verified. English interface preserved. Language switch tested. Static SPA synced.

See also: `docs/CHINESE_UI_GUIDE.md`, `docs/CHINESE_UI_TERMINOLOGY.md`

## Artifact Resolver State

| Test Suite | Result |
|-----------|--------|
| Component tests | 6 passed |
| API contract tests | 26 passed |
| CLI contract tests | 9 passed |
| Journey artifact checks | All passing |

## Journey Harness Results

### Harness Properties

- **File:** `scripts/journey_real_backend.py` (1272 lines)
- **Real CLI:** Yes (subprocess)
- **Real FastAPI subprocess:** Yes (uvicorn)
- **Real HTTP:** Yes (urllib)
- **Real SQLite:** Yes
- **Real Object Store:** Yes
- **Real Export:** Yes
- **TestClient usage:** None
- **Internal Service/Repository calls:** None
- **sqlite3.connect:** Read-only diagnostic only (mode=ro)

### Individual Group Results

| Group | Total | Passed | Failed | Skipped | Blocked | Exit |
|-------|-------|--------|--------|---------|---------|------|
| bootstrap | 13 | 13 | 0 | 0 | 0 | 0 |
| run | 18 | 18 | 0 | 0 | 0 | 0 |
| logs | 14 | 14 | 0 | 0 | 0 | 0 |
| artifact | 14 | 13 | 0 | 1 | 0 | 0 |
| privacy | 8 | 8 | 0 | 0 | 0 | 0 |
| export | 13 | 13 | 0 | 0 | 0 | 0 |
| storage | 14 | 14 | 0 | 0 | 0 | 0 |
| research | 19 | 19 | 0 | 0 | 0 | 0 |
| reports | 14 | 14 | 0 | 0 | 0 | 0 |
| doctor | 15 | 15 | 0 | 0 | 0 | 0 |
| lifecycle | 9 | 9 | 0 | 0 | 0 | 0 |

All 11 groups pass independently with exit code 0.

### First All Run

| Metric | Value |
|--------|-------|
| Total checks | 96 |
| Passed | 95 |
| Failed | 0 |
| Skipped | 1 |
| Blocked | 0 |
| Commands | 13 total, 10 succeeded |
| HTTP | 46 total, 39 2xx, 0 unexpected_4xx, 0 5xx, 0 timeouts |
| Server started | True |
| Server stopped | True |
| Port released | True |
| Residual processes | 0 |
| Temp dir removed | True |
| Duration | 31.24s |
| Exit code | 0 |

### Second All Run

| Metric | Value |
|--------|-------|
| Total checks | 96 |
| Passed | 95 |
| Failed | 0 |
| Skipped | 1 |
| Blocked | 0 |
| Commands | 13 total, 10 succeeded |
| HTTP | 46 total, 39 2xx, 0 unexpected_4xx, 0 5xx, 0 timeouts |
| Server started | True |
| Server stopped | True |
| Port released | True |
| Residual processes | 0 |
| Temp dir removed | True |
| Duration | 32.16s |
| Exit code | 0 |

Both runs used independent temporary directories.

### Chinese UI Verification Run

| Metric | Value |
|--------|-------|
| Total checks | 96 |
| Passed | 95 |
| Failed | 0 |
| Skipped | 1 |
| Blocked | 0 |
| Commands unexpected failed | 0 |
| Commands timed out | 0 |
| HTTP unexpected 4xx | 0 |
| HTTP 5xx | 0 |
| HTTP timeouts | 0 |
| Server stopped | True |
| Port released | True |
| Residual processes | 0 |
| Temp dir removed | True |
| Duration | 42.23s |
| Exit code | 0 |

This run used the configured Python 3.13 interpreter. An initial attempt through the system `python` resolved to Python 3.9 and failed before project initialization because `typer` was not installed; that environment failure is retained as `.test-results/freeze/chinese-ui-journey-initial-failure.log`.

### Skipped Check

- `artifact_checksum_match`: Skipped because the artifact API does not return a `checksum` field in the current schema. This is a product limitation, not a harness gap.

### Server Lifecycle Evidence

| Property | Value |
|----------|-------|
| Start command | `python -m researchtrace.cli.app open --host 127.0.0.1 --port <random> --no-browser` |
| PID | Recorded per run |
| Host | 127.0.0.1 |
| Port | Random free port |
| Readiness | `/api/v1/health` poll (up to 40 attempts, 1s interval) |
| Stop method | SIGTERM (terminate), fallback kill |
| Server exit code | Recorded (typically 1 on Windows after SIGTERM) |
| Port released | Verified with 5-attempt retry |
| Residual processes | 0 (checked via psutil PID tree) |
| Temp dir removed | Verified post-cleanup |

## Security Regression

| Metric | Value |
|--------|-------|
| Selected | 94 |
| Passed | 93 |
| Failed | 0 |
| Skipped | 1 |
| Exit code | 0 |

Covers: Artifact Resolver ambiguous, Privacy ambiguous, Fake PNG, Format Detector, denylist, Secret redaction, Export Verify, Export tamper, Storage GC race, Storage GC fail-closed, RunLog recovery, Schema incompatible, API Traceback desensitization.

## Compileall

```
python -m compileall -q src tests scripts
```

PASS - all modules compile cleanly.

## Changes Made in This Cycle

**Modified files:**
- Frontend i18n module and dictionaries — unified `zh-CN` / `en-US` contract, locale normalization, formatters, and display-layer enum localization
- Frontend components and pages — localized dates, statuses, difference types, theme labels, automatic port label, and L/R accessibility text
- `web/src/pages/Reports.tsx` — moved HTML preview object URL creation to an effect with cleanup
- Frontend tests — added locale-contract, formatter, and Blob URL lifecycle coverage
- `web/index.html` and generated static SPA — default `zh-CN`; removed invalid `/vite.svg`
- Chinese UI documentation and final evidence index — synchronized with this verification run

No Python production code was modified in this cycle.

### Removed Weak Assertions

| Old | New |
|-----|-----|
| `core_tables: self._check(..., True)` | Read-only SQLite diagnostic checking actual table names |
| `project_identifier: self._check(..., True)` | Read from actual config file |
| `dup_init_stable: self._check(..., True)` | Real re-init + config/db/integrity check |
| `stderr_stable: self._check(..., True)` | Based on actual run exit code and stderr content |
| `artifact content: 200 or 404` | Strict 200 for download; 200 or 415 for content (MIME limit) |
| `artifact_invalid_422` (duplicate) | Single `artifact_invalid_id_422` |
| `duration_seconds=0` | Real monotonic timing |
| `residual_processes=0` | Real psutil PID tree check |
| `researchtrace_import_path="<researchtrace>"` | Actual import path |
| `exit_code = 1 if any(failed)` | Checks failed/blocked/commands/http/server/port/residual/tmpdir |

### New Checks Added

| Check | Group | Purpose |
|-------|-------|---------|
| artifact_precondition_missing | artifact | Fails if no artifacts produced |
| artifact_content_consistent | artifact | Download content equality |
| artifact_checksum_match | artifact | Checksum verification (skipped if unavailable) |
| artifact_invalid_id_422 | artifact | Unique name replacing duplicate |
| export_tamper_verify_fails | export | Tampered bundle must fail verify |
| export_tamper_no_traceback | export | No traceback on tamper failure |
| storage_gc_execute | storage | GC execute stability |
| storage_gc_idempotent | storage | Second GC execute idempotency |
| group_add_run | research | Add run to group |
| group_member_present | research | Verify membership |
| group_add_duplicate_stable | research | Duplicate add stability |
| group_remove_run | research | Remove run from group |
| decision_link | research | Link decision to run |
| decision_unlink | research | Unlink decision from run |
| failure_memory_detail | research | Failure detail retrieval |
| failure_memory_list | research | Failure list retrieval |
| report_json_parseable | reports | JSON re-parseable |
| report_json_structure | reports | JSON has expected structure |
| report_html_structure | reports | HTML contains tags |
| doctor_api_200 | doctor | Doctor endpoint responds 200 |
| doctor_response_structure | doctor | Response is valid JSON dict |
| doctor_checks_present | doctor | Checks array non-empty |
| doctor_warnings_structure | doctor | Warnings is list |
| doctor_healthy_semantics | doctor | overall_status field present |
| doctor_no_traceback | doctor | No traceback in response |
| doctor_no_source_leak | doctor | No source tree paths leaked |
| doctor_storage_check_present | doctor | Storage diagnostic present |
| doctor_runlog_check_present | doctor | RunLog diagnostic present |
| server_stopped | lifecycle | Server process terminated |
| server_exit_code_recorded | lifecycle | Exit code captured |
| port_released | lifecycle | Port no longer listening (with retry) |
| residual_processes_zero | lifecycle | No lingering server processes |
| temporary_project_removed | lifecycle | Temp dir cleaned up |

---

## Unresolved Items

### post_freeze_blocker (documented, not blocking freeze)

The previous Reports Blob URL issue is resolved. HTML preview URLs are created in `useEffect` after commit and revoked on content/format changes and unmount.

### Known Limitations

1. **artifact_checksum_match skipped**: The artifact API does not expose a checksum field in the current response schema. This prevents runtime checksum verification via the public API.
2. **Artifact content 415**: Binary artifacts return 415 from the content preview endpoint (correct product behavior). Only text/image artifacts support content preview.
3. **Server exit code 1**: On Windows, SIGTERM causes exit code 1 rather than 0. This is platform-expected behavior, not an error.

---

## Verification Scope

| Area | Status |
|------|--------|
| Windows source checkout | VERIFIED |
| Frontend | VERIFIED |
| Artifact Resolver | VERIFIED |
| Storage/RunLog/Export | VERIFIED via pytest + journey |
| Security tests | VERIFIED |
| POSIX runtime | BLOCKED (independent audit: ProcessRunner hang) |
| Browser Journey | NOT VERIFIED |
| Wheel build | NOT VERIFIED |
| Installed wheel | NOT VERIFIED |
| Cross-platform | NOT VERIFIED |

## Status Matrix

```
artifact_resolver_integrated=
    main_agent_reported_integration_verified_windows

source_checkout_smoke_journey_verified=true
source_checkout_journey_verified=
    main_agent_reported_integration_verified_windows

chinese_ui_fixed=
    codex_reported_component_verified_windows

locale_contract_fixed=
    codex_reported_component_verified_windows

i18n_tests_added=
    codex_reported_component_verified_windows

localized_dates_verified=
    codex_reported_component_verified_windows

localized_status_display_verified=
    codex_reported_component_verified_windows

frontend_quality_gate=
    codex_reported_true

frontend_browser_journey_verified=false
wheel_verified=false
installed_wheel_verified=false

posix_runtime_blocked=true
cross_platform_verified=false
release_ready=false
feature_freeze=historical_checkpoint_superseded_below
```

## Notes

- `.github` directory exists but `.git` is empty (no history). Repository delivery requires restoring `.github` in a proper git clone.
- Historical task and audit records are retained locally, excluded from public
  source delivery, and do not represent current system state.
- Evidence file index: see `docs/FINAL_AUDIT_EVIDENCE_INDEX.md`.

---

## Pre-Wheel closure checkpoint (2026-07-29)

This checkpoint supersedes the earlier historical freeze setting above.
The dependency-lock, regression, and final cleanup requirements pass. The 14
formerly ACL-protected generated roots were removed and independently
confirmed absent before and after the final gates. See
`docs/PRE_WHEEL_ADMISSION.md` and
`.test-results/freeze/pre-wheel-cleanup-manifest.json`.

```text
pre_wheel_closure_status=completed
pre_wheel_scope_escalation=doctor_service_silent_exception_warning_only

static_contract_gate=codex_reported_true
release_verifier_preflight=codex_reported_component_verified_windows
dependency_strategy_defined=codex_reported_component_verified_windows
chinese_ui_completeness=codex_reported_component_verified_windows
windows_source_checkout_gate=codex_reported_true

uv_lock_verified=true
dependency_lock_blocked_by_network=false
package_lock_registry_correction_blocked_by_external_approval=false
generated_cleanup_blocked_by_acl=false
acl_cleanup_blocked=false
clean_source_tree=true
wheel_phase_candidate=codex_reported_true
feature_freeze=true

wheel_verified=false
installed_wheel_verified=false
frontend_browser_journey_verified=false
posix_runtime_blocked=true
cross_platform_verified=false
release_ready=false
ci_workflow_present=true
ci_runtime_verified=false
```

---

## Wheel and installed-wheel checkpoint (2026-07-30)

This checkpoint supersedes the earlier `wheel_verified=false` and
`installed_wheel_verified=false` values for the Windows local-wheel scope only.
It does not supersede any cross-platform, browser, CI-runtime, dependency-risk,
or release-readiness limitation.

The formal artifact is
`dist/researchtrace-0.1.0-py3-none-any.whl` (248,367 bytes), SHA-256
`481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea`.
It was produced by `uv build --wheel`; no sdist was built. Its 74 members,
metadata, console entry point, production SPA, migrations `001` through `005`,
privacy patterns, and every RECORD hash/size passed inspection.

Fresh Windows Python 3.13 environments passed both online and offline local
wheel installation with dependencies enabled. The installed import, static
root, and migration root resolved under `site-packages`; no editable/PTH source
reference was present. Installed CLI initialization, a captured experiment,
Alembic head `005`, real loopback HTTP, nine key APIs, localized production SPA,
uninstall/reinstall, five dedicated smoke tests, and the wheel-only release
verifier passed.

Current source regression reports:

- compileall exit 0;
- 25/25 import checks;
- 722 pytest passes, 23 pre-existing skips, and one Starlette/httpx
  deprecation warning;
- 17/17 static contracts;
- real-backend Journey exit 0 with 95 passes, one skip, no failures or blockers,
  its duplicate-manifest warning retained, port released, and zero residual
  processes.

Known non-fatal execution conditions are retained in the evidence: the first
network-sandboxed build exit 2, initial audit/harness quoting and response-shape
errors, Windows server signal exit codes, default pytest temp ACL errors, and
the release verifier's corrected Vite hash-regex defect.

Final cleanup removed the external online/offline environments, projects,
wheelhouse, temporary uv/cache, verifier reports, pytest roots, and all newly
generated Python/test caches. The read-only inventory reports zero external
verification roots, node_modules, venvs, Python caches, test caches, source
archives, known residual processes, or listening task ports. `dist/` contains
only the verified wheel.

See `docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md` and the current evidence
table in `docs/FINAL_AUDIT_EVIDENCE_INDEX.md`.

```text
wheel_phase_status=codex_reported_completed
wheel_built=codex_reported_true
wheel_metadata_verified=codex_reported_true
wheel_contents_verified=codex_reported_true
wheel_privacy_scan_verified=codex_reported_true
wheel_verified=codex_reported_true

installed_wheel_online_install_verified=codex_reported_true
installed_wheel_import_isolation_verified=codex_reported_true
installed_wheel_cli_verified=codex_reported_true
installed_wheel_project_init_verified=codex_reported_true
installed_wheel_run_verified=codex_reported_true
installed_wheel_migrations_verified=codex_reported_true
installed_wheel_api_verified=codex_reported_true
installed_wheel_spa_verified=codex_reported_true
installed_wheel_uninstall_reinstall_verified=codex_reported_true
installed_wheel_offline_verified=true
installed_wheel_verified=codex_reported_true

frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

## Windows launcher and installer candidate (2026-08-02)

The unchanged audited Wheel was packaged with official CPython 3.13.2 Windows
amd64 embeddable, an offline 33-Wheel runtime wheelhouse, a standard-library
launcher, and Inno Setup 7.0.2. The launcher uses one loopback TCP port and a
Windows named pipe for verified lifecycle control.

```text
windows_embedded_runtime_built=codex_reported_true
windows_system_python_not_required=codex_reported_true
windows_node_not_required=codex_reported_true
windows_launcher_built=codex_reported_true
windows_launcher_first_run_verified=codex_reported_true
windows_launcher_single_instance_verified=codex_reported_true
windows_launcher_loopback_only_verified=codex_reported_true
windows_launcher_stop_verified=codex_reported_true
windows_installer_built=codex_reported_true
windows_installer_silent_install_verified=codex_reported_true
windows_installer_uninstall_verified=codex_reported_true
windows_user_data_preservation_verified=codex_reported_true
windows_installer_reinstall_verified=codex_reported_true
windows_installer_offline_runtime_verified=codex_reported_true
windows_launcher_phase_status=codex_reported_completed
windows_installer_candidate=codex_reported_true_pending_independent_audit
installer_signed=false
frontend_browser_journey_verified=false
ci_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

## User manual cleanup verification (2026-08-01)

The user removed the three ACL-blocked test-cache roots. A final Codex
read-only check confirmed that all three exact paths are absent; `*.pyc`, test
`*.tar.gz`, task temporary directories, Python cache directories, and task
processes all count zero. The freeze evidence, Wheel, and GitHub workflow remain
present, and the Wheel SHA-256 is unchanged.

```text
wheel_closure_status=completed
wheel_closure_cleanup_complete=true
cleanup_blocked_by_filesystem_acl=false
cleanup_blocked_by_execution_policy=false
wheel_phase_ready_for_independent_recheck=true
launcher_phase_candidate=codex_reported_true

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

### Final current status (2026-08-04)

The Windows installer independent-audit closure is the latest checkpoint even
though earlier Wheel history is retained above.

```text
windows_installer_closure_status=codex_reported_completed
windows_installer_ready_for_independent_recheck=true
installer_minimum_os_gate=codex_reported_true
build_dependency_lock_enforcement=codex_reported_true
runtime_lock_consistency=codex_reported_true
build_script_portability=codex_reported_true
installer_privacy_scan_coverage=codex_reported_true
launcher_log_redaction_coverage=codex_reported_true
server_log_redaction_coverage=codex_reported_true
windows_installer_rebuilt=codex_reported_true
windows_installer_dynamic_reverification=codex_reported_true
installer_signed=false
frontend_browser_journey_verified=false
ci_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

### Current effective status after the Windows installer closure

The 2026-08-04 Windows installer independent-audit blocker closure documented
above is chronologically current and supersedes earlier Windows installer
candidate hashes and readiness values. Historical Wheel checkpoints remain
preserved for audit history.

```text
windows_installer_closure_status=codex_reported_completed
windows_installer_ready_for_independent_recheck=true
installer_signed=false
frontend_browser_journey_verified=false
ci_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

---

## Windows installer independent-audit blocker closure (2026-08-04)

This is the current checkpoint for the Windows installer candidate and
supersedes the 2026-08-02 installer hash, while leaving release and
cross-platform limitations unchanged.

- The installer now has `MinVersion=10.0`. Windows 10 22H2 x64 is the verified
  platform; Windows 11 is technically allowed but not independently verified;
  Windows 8.1 and earlier are rejected.
- The build root is derived from the script location and must contain
  `pyproject.toml`, `uv.lock`, `src/researchtrace`, and the audited formal Wheel.
  The Wheel hash gate remains
  `481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea`.
- The default dependency path selects exact Windows CPython 3.13 Wheels from
  `uv.lock`: 33 locked packages, 33 runtime packages, zero missing, zero
  unexpected, zero version mismatches, and zero sdist.
- Runtime preparation redacts upstream local-user build paths with
  length-preserving replacements, updates affected RECORD hashes, and rechecks
  imports. The final installer scan has zero real local path, build path, and
  credential hits; 37 explicit defensive/example literals are classified as
  `security_rule_literal`.
- Launcher and service output use a write-before-persist redaction path covering
  the install root, user-data root, configured project, temporary directory,
  username, credentials, and sensitive query parameters. A controlled
  `NotADirectoryError` retained its traceback and error type without retaining
  the test paths.
- The rebuilt unsigned EXE is 16,687,219 bytes with SHA-256
  `b8103e2243f067dd962ff4a89bcf39f1b127d827997cbc3608fc67debd18933f`;
  the previous hash was
  `4abb2ad684e8c2678778925c8ef3395fe35c58ddaae01acc4028aff863549ccb`.
- External dynamic verification passed: 1,852 installed-file hashes, embedded
  Python, migration 005, ten APIs, Chinese SPA, loopback-only listener,
  single-instance reuse, controlled log failure, stop/port release, zero
  residual process, uninstall, program removal, project/database/Artifact
  preservation, reinstall, old-project readback, and zero observed external
  connections during install and first launch.
- Final targeted tests passed 60/60; audit/release tests passed 29/29; the formal
  Wheel audit passed; the offline Release Verifier passed 18/18; compileall,
  imports 25/25, and static contracts 17/17 exited 0. Earlier dependency
  transport, sandbox registry ACL, log-redaction, and uninstall-race failures
  remain preserved under attempt-specific evidence names.

```text
installer_minimum_os_gate=codex_reported_true
build_dependency_lock_enforcement=codex_reported_true
runtime_lock_consistency=codex_reported_true
build_script_portability=codex_reported_true
installer_privacy_scan_coverage=codex_reported_true
launcher_log_redaction_coverage=codex_reported_true
server_log_redaction_coverage=codex_reported_true
windows_installer_rebuilt=codex_reported_true
windows_installer_dynamic_reverification=codex_reported_true
windows_installer_closure_status=codex_reported_completed
windows_installer_ready_for_independent_recheck=true

installer_signed=false
frontend_browser_journey_verified=false
ci_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

---

## Authorized Wheel-closure continuation (2026-08-01)

This section records the authorized continuation and supersedes the two
blockers described in the later historical 2026-07-30 checkpoint.

- The authorized official-PyPI Wheel-only verifier ran in a fresh external
  environment and passed 18/18 checks: build 1/1, installed-wheel 15/15,
  security 1/1, and frontend 1/1. It exited 0 naturally in 113.9 seconds.
- The Wheel remained 248,367 bytes with SHA-256
  `481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea`.
  No editable install or `--no-deps` was used. The external venv, pip cache,
  process temp, raw report, and raw stdout were deleted.
- Final targeted regressions passed: audit tool 19/19 and Release Verifier
  10/10. Five simulated usernames produced the same audit result with zero
  path and credential hits. All 23 prior core evidence files remain present.
- Ordinary exact-path deletion removed `scripts/__pycache__`,
  `tests/__pycache__`, and `tests/unit/__pycache__`.
- Ordinary deletion of `.pytest_cache`, `.test-tmp-wheel-audit`, and
  `.test-tmp-release-verifier` failed with `UnauthorizedAccessException`.
  Those three roots contain 54 cache directories, 412 `*.pyc` files, and one
  temporary test archive. No ACL or ownership change was attempted, and no
  task process remains.

```text
wheel_closure_status=codex_reported_partial
wheel_closure_blocker=three_authorized_test_cache_roots_blocked_by_windows_acl
wheel_audit_tool_determinism=codex_reported_true
wheel_audit_false_positive_regression=codex_reported_true
wheel_audit_real_path_detection=codex_reported_true
wheel_hash_unchanged=true
wheel_only_release_verifier_current_run=true
wheel_only_release_verifier_passed=true
wheel_closure_cleanup_complete=false
cleanup_blocked_by_filesystem_acl=true
cleanup_blocked_by_execution_policy=false
wheel_phase_ready_for_independent_recheck=false
launcher_phase_candidate=false

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

### Historical user manual cleanup checkpoint

The user cleanup verification above supersedes the historical ACL-blocked
cleanup values. All Wheel-closure requirements are now complete; release and
cross-platform limitations remain unchanged.

```text
wheel_closure_status=completed
wheel_closure_cleanup_complete=true
cleanup_blocked_by_filesystem_acl=false
cleanup_blocked_by_execution_policy=false
wheel_phase_ready_for_independent_recheck=true
launcher_phase_candidate=codex_reported_true

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

### Interruption recovery

The interruption occurred during `web/package-lock.json` correction. The file
was checked before any overwrite and was valid JSON with lockfile version 3,
482 package entries, 481 integrity values, and no empty package objects. Its
pre-correction SHA-256 was
`A789F97E3F006D446473DB44082808C299856557EE6AD54DDB06CB534EAE116C`.

npm 11.12.1 then completed a real package-lock-only resolution against
`https://registry.npmjs.org`, with scripts disabled. The corrected file has
SHA-256
`AE1744CD02449EE08FA7FE6E1E51CD40E82D23844E01F1ABDCF40B756341C317`,
remains structurally complete, and contains no persisted `resolved` URLs. A
clean external `npm ci`, all 121 frontend tests, typecheck, build, and lint
exited 0. The temporary dependency environments were deleted, and
`web/node_modules` remains absent.

The proxy/index environment and pip configuration checks found no active
override. A process-scoped retry against official PyPI installed uv 0.12.0
transiently; `uv lock` resolved 64 packages and exited 0. The generated
`uv.lock` is valid TOML and lists only the official PyPI registry source.

All 14 denied roots were confirmed as project-internal, test-generated caches.
The user subsequently removed them. Independent checks before the final gates
and after all gate execution confirmed every exact path absent. The final
read-only tree scan also reports zero `.pytest_cache`, `__pycache__`,
`.test-cache*`, `.test-tmp*`, `*.pyc`, ZIP/tar/7z, and sensitive test file
names.

The interruption did not corrupt the lockfile or another checked project file.
The final Python suite reports 720 passed and 23 skipped; static contracts are
17/17; imports are 25/25; formal SPA inspection reports no stale JavaScript.
The final no-archive Journey reran 10 groups with 138 passed, 1 skipped, and no
failures or blockers. Its ZIP-producing export group was deliberately excluded
to comply with the prohibition on creating archives; the earlier full Journey
evidence remains separately recorded.

The final frontend gate used a fresh external dependency directory and the
corrected `web/package.json` plus `web/package-lock.json`. `npm ci` against the
official registry installed 435 packages and exited 0. The elevated local
filesystem retry was required only because the ordinary sandbox token prevented
esbuild from traversing the external directory ancestors. The successful run
reports 15 test files and 121 tests passed, typecheck exit 0, build exit 0, and
lint exit 0 with 0 errors and 36 warnings. All commands exited naturally, the
external directory was deleted, and `web/node_modules` remains absent.

```text
pre_wheel_closure_status=completed
acl_cleanup_blocked=false
generated_cleanup_blocked_by_acl=false
clean_source_tree=true
wheel_phase_candidate=codex_reported_true
feature_freeze=true

wheel_verified=false
installed_wheel_verified=false
frontend_browser_journey_verified=false
cross_platform_verified=false
release_ready=false
ci_runtime_verified=false
```

---

## Security and delivery consistency checkpoint (2026-07-29)

This section supersedes earlier Pre-Wheel status blocks in this document.

- React Router was upgraded from 6.30.4 to 7.18.1 with declarative routing
  compatibility coverage. Version 7.18.1 remains within the known affected
  range of GHSA-qwww-vcr4-c8h2.
- The advisory affects unstable RSC APIs. ResearchTrace does not use that
  affected API surface, and RSC markers are absent from the formal bundle. The
  finding is accepted only as a conditional risk for the Pre-Wheel technical
  validation stage; it does not mean that a formal release is risk-free.
- This checkpoint does not perform a breaking React Router 8 or React 19
  migration, and `release_ready=false` remains mandatory.
- The complete npm audit still contains development-toolchain risk: 1 critical,
  15 high, and 2 moderate findings outside the production runtime bundle.
- `@testing-library/user-event` is now a development dependency.
- Python metadata declares `>=3.10,<3.14`. Official PyPI uv 0.12.0 regenerated
  the lock with `requires-python = ">=3.10, <3.14"`; 64 packages resolved and
  `uv lock --check` exited 0. The temporary tool and cache were deleted.
- English and Chinese dictionaries each contain 347 matching keys.
- The CI workflow is present and statically valid; it has not run here.
- Static Wheel content and package-internal Alembic migrations passed preflight;
  no Wheel was built.
- Windows gates: 721 backend tests passed; 126 frontend tests passed;
  compileall, 25 imports, 17 contracts, typecheck, build, and lint exited 0.
- Export Journey passed 13/13 and removed its temporary archive/project. Full
  Journey passed 95 checks with one explicit skip and no failure or blocker.
- Final cleanup found no cache directory, pyc, node_modules, venv, archive, or
  stale frontend bundle.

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

### Current effective status after the Wheel checkpoint

The 2026-07-30 Wheel checkpoint is chronologically current and supersedes the
two historical false values immediately above. All other limitations in the
security-and-delivery checkpoint remain effective.

```text
wheel_phase_status=codex_reported_completed
wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
installed_wheel_offline_verified=true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

---

## Independent Wheel-audit closure checkpoint (2026-07-30)

This is the chronologically current status for the independent-audit closure
only. It does not revoke the already completed Wheel and installed-wheel
verification above.

- The Wheel remains 248,367 bytes with SHA-256
  `481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea`.
  Its 74-member manifest is unchanged and the ZIP integrity check has no bad
  member.
- The audit tool no longer searches all text for the current account's bare
  username. It deterministically detects Windows, Linux, and macOS local-user
  path shapes, including `file://` variants.
- The pre-fix baseline reproduced 30 false positives for `root`, 6 for `user`,
  and 2 for `runner`. The corrected tool produced identical successful results
  for five simulated usernames with no path or credential hits.
- Audit-tool tests passed 19/19; Release Verifier tests passed 10/10. The first
  audit-test attempt's four system-temp ACL setup errors are retained.
- All 23 prior core Wheel/installed-wheel evidence files remain present.
- `.github/workflows/quality.yml` exists. The public source archive must include
  `.github/` and the fixed Wheel, and exclude `.git/`,
  `docs/internal/history/`, `.test-results/`, caches, runtime data, and other
  ZIP/tar/7z archives.
- The current Wheel-only verifier execution is blocked by the round's explicit
  `pip install` prohibition: its `--wheel` implementation necessarily creates a
  temporary venv and invokes pip. No skip was used and no prior log was
  presented as a current run.
- The bounded cache deletion command was rejected before execution by the
  execution-approval service. The final read-only inventory therefore still
  reports 57 cache directories, 420 `*.pyc` files, two task temporary roots,
  and one temporary test archive. No task process remains.

```text
wheel_closure_status=codex_reported_partial
wheel_closure_blocker=wheel_only_verifier_pip_prohibition_and_cleanup_execution_denial
wheel_audit_tool_determinism=codex_reported_true
wheel_audit_false_positive_regression=codex_reported_true
wheel_audit_real_path_detection=codex_reported_true
wheel_hash_unchanged=true
wheel_only_release_verifier_current_run=false
wheel_closure_cleanup_complete=false
wheel_phase_ready_for_independent_recheck=false
launcher_phase_candidate=false

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

### Current effective status after the authorized continuation

The authorized Wheel-only verifier result above supersedes the historical
`wheel_only_release_verifier_current_run=false` value. Cleanup remains the
only current closure blocker.

```text
wheel_closure_status=codex_reported_partial
wheel_closure_blocker=three_authorized_test_cache_roots_blocked_by_windows_acl
wheel_audit_tool_determinism=codex_reported_true
wheel_audit_false_positive_regression=codex_reported_true
wheel_audit_real_path_detection=codex_reported_true
wheel_hash_unchanged=true
wheel_only_release_verifier_current_run=true
wheel_only_release_verifier_passed=true
wheel_closure_cleanup_complete=false
cleanup_blocked_by_filesystem_acl=true
cleanup_blocked_by_execution_policy=false
wheel_phase_ready_for_independent_recheck=false
launcher_phase_candidate=false

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

### Current effective status after user manual cleanup

The user cleanup verification supersedes the ACL-blocked values immediately
above. All Wheel-closure requirements are now complete; release and
cross-platform limitations remain unchanged.

```text
wheel_closure_status=completed
wheel_closure_cleanup_complete=true
cleanup_blocked_by_filesystem_acl=false
cleanup_blocked_by_execution_policy=false
wheel_phase_ready_for_independent_recheck=true
launcher_phase_candidate=codex_reported_true

wheel_verified=codex_reported_true
installed_wheel_verified=codex_reported_true
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
posix_runtime_blocked=true
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
feature_freeze=true
```

---

## Windows installer second independent-audit checkpoint (2026-08-04)

This checkpoint supersedes every earlier claim that the Windows installer
closure was complete. The latest independent audit failed the previous
candidate on Runtime RECORD integrity, sanitizer scope, Ubuntu CI source
compatibility, and missing dynamic freeze handoff.

The source-side fixes are implemented without modifying `src`, `uv.lock`, the
formal Wheel, or the frontend. PowerShell execution tests are platform-guarded
while eight static portability checks remain cross-platform; the normal Windows
run reported 15 passes, and the no-PowerShell simulation reported 9 passes and
6 legitimate skips. Strict RECORD, provenance, sanitizer, privacy-classification,
and handoff-validator unit coverage is passing.

The old Runtime and old EXE were removed from their formal paths and placed in
a recoverable task quarantine. No replacement candidate is currently claimed:
the approval layer refused the authorized official Inno download before process
creation because the current account reached its approval usage limit, and no
local ISCC, official CPython embeddable ZIP, or locked wheelhouse was available.

```text
windows_test_platform_isolation=codex_reported_true
ubuntu_ci_source_compatibility=codex_reported_true
ubuntu_ci_runtime_verified=false
runtime_distribution_record_integrity=not_yet_rebuilt
third_party_wheel_payload_immutability=source_implementation_verified_only
runtime_wheel_provenance_chain=not_yet_generated_for_final_runtime
runtime_sanitizer_scope_control=component_verified
windows_installer_rebuilt=false
windows_installer_dynamic_reverification=false
windows_dynamic_freeze_evidence_retained=partial
audit_handoff_completeness=false
windows_installer_second_closure_status=partial
windows_installer_ready_for_independent_recheck=false

installer_signed=false
ci_runtime_verified=false
frontend_browser_journey_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

---

## Windows installer second independent-audit closure result (2026-08-08)

This result supersedes the 2026-08-04 checkpoint. A clean CPython 3.13.2
embeddable Runtime was assembled from the unchanged formal ResearchTrace Wheel
and 32 locked third-party binary Wheels. All 33 distribution RECORD files and
1,785 rows pass path, existence, digest, and size checks. The 1,711 third-party
payload files are byte-identical to the locked Wheels; modified binary, source,
metadata, and documentation payload counts are all zero.

Inno Setup 7.0.2 compiled a new current-user candidate. Fresh external silent
install, first launch, migration 005, ten API checks, Chinese SPA/current assets,
single-instance reuse, loopback-only binding, bounded stop, uninstall, user-data
preservation, and same-candidate reinstall all passed. Monitoring observed zero
external connections and zero system-Python, Node.js, or npm process use.

```text
windows_installer_second_closure_status=completed
windows_installer_ready_for_independent_recheck=codex_reported_true
windows_embedded_runtime_built=codex_reported_true
runtime_distribution_record_integrity=codex_reported_true
runtime_record_rows=1785
third_party_payload_files=1711
third_party_payload_modified_files=0
formal_wheel_hash_unchanged=true
windows_installer_sha256=06e66a36b12a088ff1e2386056d79711134fcce6bcf1c19d5a7d293bd20e73c8
windows_installer_dynamic_reverification=codex_reported_true
windows_installer_uninstall_verified=codex_reported_true
windows_installer_reinstall_verified=codex_reported_true
windows_installer_offline_runtime_verified=codex_reported_true
audit_handoff_completeness=codex_reported_true
installer_signed=false
ubuntu_ci_source_compatibility=codex_reported_true
ubuntu_ci_runtime_verified=false
frontend_browser_journey_verified=false
ci_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```

---

## CI workflow source closure (2026-08-08)

The pytest timeout dependency is locked at 2.4.0 in the uv development group,
without changing runtime or frozen Wheel metadata. The installed-Wheel matrix
now uses cross-platform venv discovery for Windows, Ubuntu, and macOS and tests
exactly one downloaded `dist/*.whl` in an isolated temporary project.

Local workflow contracts, Python partitions, coverage, formal Wheel audit,
imports, static contracts, frontend lint/typecheck/tests/build, and installed
Wheel smoke checks passed. The GitHub Actions runtime gate remains unverified
because the directory is not a Git repository and no accurate remote commit can
be identified.

```text
pytest_timeout_ci_dependency=codex_reported_true
pytest_timeout_runtime_dependency=false
windows_installed_wheel_ci_paths=codex_reported_true
ci_workflow_contracts=codex_reported_true
ci_local_equivalent_validation=codex_reported_true
ci_source_closure_status=codex_reported_completed
github_actions_runtime_verification=blocked_no_git_repository_context
ci_runtime_verified=false
installer_signed=false
windows_installer_phase_closed=true
frontend_browser_journey_verified=false
windows_11_independently_verified=false
posix_runtime_verified=false
linux_installed_wheel_verified=false
macos_installed_wheel_verified=false
cross_platform_verified=false
release_ready=false
feature_freeze=true
```
