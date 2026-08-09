# ResearchTrace audit evidence index

Generated: 2026-07-30  
Current checkpoint: Wheel independent-audit closure completed after user manual
cleanup and Codex read-only verification

`.test-results/` is local audit evidence and is excluded from public source
delivery.

## Source evidence

| Evidence | Location |
|---|---|
| Current freeze status | `docs/FINAL_FREEZE_STATUS.md` |
| Wheel and installed-wheel verification | `docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md` |
| Admission matrix | `docs/PRE_WHEEL_ADMISSION.md` |
| Archive exclusions | `docs/SOURCE_ARCHIVE_EXCLUSIONS.md` |
| CI workflow | `.github/workflows/quality.yml` |
| Static contracts | `scripts/static_contract_checks.py` |
| Wheel content preflight | `scripts/wheel_content_preflight.py` |
| Built-wheel audit | `scripts/audit_wheel.py` |
| Wheel-only release verifier | `scripts/verify_release.py --wheel` |
| Dependency classification | `scripts/dependency_security_matrix.py` |
| Router compatibility tests | `web/src/test/RouterCompatibility.test.tsx` |

## Current local evidence

| File | Result |
|---|---|
| `security-delivery-npm-audit-before.json` | All: 1 critical, 15 high, 4 moderate; production: see separate file |
| `security-delivery-npm-audit-production-before.json` | Production: 0 critical, 0 high, 2 moderate |
| `security-delivery-npm-audit-after.json` | All: 1 critical, 17 high, 2 moderate |
| `security-delivery-npm-audit-production-after.json` | Production: 0 critical, 2 high; React Router 7.18.1 remains in the advisory's affected range |
| `security-delivery-dependency-matrix.json` | Production/development classification and conditional Pre-Wheel risk acceptance for an unused unstable-RSC API |
| `security-delivery-npm-ci.log` | External official-registry install, exit 0 |
| `security-delivery-router-tests.log` | React Router compatibility 5/5 |
| `security-delivery-frontend-tests.log` | 16 files, 126 tests, exit 0 |
| `security-delivery-typecheck.log` | Exit 0 |
| `security-delivery-build.log` | 1,442 modules, exit 0 |
| `security-delivery-lint.log` | 0 errors, 36 warnings, exit 0 |
| `security-delivery-pytest.log` | 721 passed, 23 skipped, 1 warning, exit 0 |
| `security-delivery-pytest-long-path-failure.log` | Preserved first-run long-path failure |
| `security-delivery-compileall.log` | Exit 0 |
| `security-delivery-imports.log` | 25/25 |
| `security-delivery-static-contract.log` | 17/17 |
| `security-delivery-export-tests.log` | 13/13; temporary project removed |
| `security-delivery-journey.log` | 95 passed, 1 skipped, exit 0 |
| `security-delivery-journey.json` | Sanitized machine-readable Journey result |
| `security-delivery-i18n-check.json` | 347/347; no set/value/placeholder differences |
| `security-delivery-wheel-content-preflight.json` | Static and Alembic packaging preflight passed; wheel not built |
| `security-delivery-formal-spa.json` | Current assets and both languages present; stale assets absent |
| `security-delivery-uv-tool.log` | uv 0.12.0 version, official source, size, and executable SHA-256 |
| `security-delivery-uv-lock.log` | Official-PyPI `uv lock`; 64 packages; exit 0 |
| `security-delivery-uv-lock-check.log` | `uv lock --check`; exit 0 |
| `security-delivery-uv-lock-validation.json` | Valid TOML, Python range, sources, path scan, and lock SHA-256 |
| `security-delivery-uv-cleanup.log` | External tool and cache deleted |
| `security-delivery-clean-tree.json` | Final read-only cleanup counts |
| `pre-wheel-cleanup-manifest.json` | Current final cleanup manifest |
| `pre-wheel-dependency-check.json` | Current lock and dependency status |

Initial Router assertion, PowerShell entry-point, sandbox ACL, and typecheck
failures are retained under descriptive `security-delivery-*-failure.log`
filenames; none is overwritten or represented as a passing command.

## Wheel and installed-wheel evidence (2026-07-30)

| File | Result |
|---|---|
| `wheel-build.log` | `uv build --wheel`; first sandbox-network exit 2 retained; authorized retry exit 0; no sdist |
| `wheel-build-metadata.json` | Toolchain, attempts, artifact size, and SHA-256 |
| `wheel-contents.json` | 74 members; metadata, package, SPA, and migrations passed |
| `wheel-record-check.json` | 74 rows; no missing, extra, duplicate, hash, or size error |
| `wheel-privacy-scan.json` | No credential-shaped, local-path, or username value; defensive marker literals classified |
| `wheel-hash.txt` | Wheel SHA-256 |
| `installed-wheel-environment.json` | Windows/Python/toolchain and redacted external layout |
| `installed-wheel-online-install.log` | Fresh Python 3.13 environment; dependencies enabled; exit 0 |
| `installed-wheel-pip-check.log` | No broken requirements; exit 0 |
| `installed-wheel-import-path.log` | Import, static, and migrations under external `site-packages` |
| `installed-wheel-cli.log` | Help/version pass; invalid command returns readable exit 1 |
| `installed-wheel-init.log` | External project initialization; launch precondition failure retained |
| `installed-wheel-run.log` | Succeeded run, finalized stdout/stderr, two artifacts, two metrics |
| `installed-wheel-migrations.json` | Package-internal migrations; Alembic `005`; core tables present |
| `installed-wheel-http.log` | Installed CLI loopback server; first harness shape failure retained; retry passed |
| `installed-wheel-api.json` | Nine real HTTP API checks; all 200; no 500/unexpected 4xx |
| `installed-wheel-spa.json` | Exact installed index, `zh-CN`, bilingual bundle, assets and fallbacks passed |
| `installed-wheel-process-cleanup.json` | Signal exit recorded; port released; zero residual processes |
| `installed-wheel-uninstall.log` | Import, CLI, package, and metadata removal proved |
| `installed-wheel-reinstall.log` | Same wheel reinstalled; pip check and five smoke tests passed |
| `installed-wheel-release-verifier.log` | Wheel-only verifier; regex failure/fix retained; final 18/18 checks passed |
| `installed-wheel-offline-install.log` | 33-wheel wheelhouse; no-index install, init, and run passed |
| `installed-wheel-regression.log` | 722 pytest passes, 23 skips, one warning; all required source gates exit 0 |
| `installed-wheel-cleanup.json` | Final external and source-tree cleanup manifest |
| `wheel-phase-final-matrix.json` | Final Wheel and installed-wheel status matrix |

All 23 core Wheel/installed-wheel evidence files from `wheel-build.log` through
`installed-wheel-regression.log` were checked individually in this closure
round. All 23 still exist; `previous_installed_wheel_evidence_missing=false`.

## Independent Wheel-audit closure evidence (2026-07-30)

| File | Result |
|---|---|
| `wheel-audit-tool-tests-initial-temp-acl-failure.log` | Preserved first run: 15 passed, 4 temp-root ACL errors, pytest exit 1 |
| `wheel-audit-tool-tests.log` | Task-scoped temp rerun: 19/19 passed, exit 0 |
| `wheel-audit-determinism.json` | Five simulated usernames; identical result, path/credential hits 0 |
| `wheel-audit-final.json` | Real Wheel: 74 members, privacy and RECORD checks passed, exit 0 |
| `wheel-audit-final.log` | Sanitized real-Wheel audit summary |
| `release-verifier-tests.log` | Release Verifier unit tests 10/10, exit 0 |
| `release-verifier-wheel-only.log` | Help exited 0; execution not run because Wheel mode necessarily invokes prohibited `pip install` |
| `wheel-closure-evidence-privacy-scan.json` | Freeze evidence scan passed after placeholder-only redaction; historical failures retained |
| `wheel-closure-cleanup.json` | Cleanup command blocked before execution; residual counts retained truthfully |
| `wheel-closure-final-matrix.json` | Truthful partial matrix for the current closure round |
| `release-verifier-wheel-only-final.json` | Authorized official-PyPI Wheel-only verifier: 18/18, exit 0; external environment deleted |
| `release-verifier-wheel-only-final.log` | Sanitized command, category counts, hash, natural exit, and cleanup result |
| `wheel-audit-tool-tests-final.log` | Final audit-tool regression: 19/19, exit 0 |
| `release-verifier-tests-final.log` | Final Release Verifier unit regression: 10/10, exit 0 |
| `wheel-audit-determinism-final.json` | Final five-username deterministic result; username redacted in evidence |
| `wheel-closure-cleanup-final.json` | Three `__pycache__` roots deleted; three test-cache roots remain ACL-blocked |
| `wheel-closure-manual-cleanup-final.json` | User cleanup independently confirmed: all residual counts 0 and Wheel hash unchanged |
| `wheel-closure-manual-cleanup-final.log` | Sanitized final read-only cleanup command result, exit 0 |

The current audit regenerated `wheel-contents.json`,
`wheel-record-check.json`, `wheel-privacy-scan.json`, and `wheel-hash.txt`
directly from the unchanged Wheel. No historical failure evidence was
overwritten.

## Not generated or verified

- Browser Journey evidence
- POSIX, Linux, macOS, or cross-platform runtime evidence
- CI runtime evidence
- Release-readiness evidence

These remain false in the status matrix.

## Windows launcher and installer candidate evidence (2026-08-02)

| Evidence | Result |
|---|---|
| `windows-distribution-architecture.md` | Fixed embedded-Python/Inno architecture and scope boundaries |
| `python-embed-download.json` / `python-runtime-hash.json` | Official CPython 3.13.2 download and runtime hashes |
| `windows-wheelhouse-manifest.json` / `windows-wheelhouse-hashes.json` | 33 Windows Wheels, zero sdist, hashes recorded |
| `windows-runtime-layout.json` / `windows-runtime-import-check.json` | 1,852 runtime files; imports 25/25 |
| `windows-launcher-tests.log` | Final Windows tests 16/16; all earlier failures retained |
| `windows-launcher-first-run.json` | Default project, migration 005, health 200 |
| `windows-launcher-second-run.json` | Same PID, port, project, and start time |
| `windows-launcher-stop.json` | Graceful stop; zero target/child process and listener |
| `windows-loopback-binding.json` | One TCP listener, only `127.0.0.1`; named-pipe control |
| `windows-installer-build.log` / `windows-installer-hash.txt` | Inno compile and formal installer hash |
| `windows-installer-manifest.json` / `windows-installer-privacy-scan.json` | 1,852 audited inputs; privacy scan passed |
| `windows-installer-silent-install.log` / `windows-installed-files.json` | Real external silent install and exact input hashes |
| `windows-installed-runtime-check.json` | Embedded runtime/package origin; no system Python/Node/npm |
| `windows-installed-api.json` / `windows-installed-spa.json` | Ten APIs and Chinese SPA/current assets returned 200 |
| `windows-installer-uninstall.log` | Program files and shortcuts removed; final target directory absent |
| `windows-user-data-preservation.json` | Project, DB, three Artifact records, one run retained |
| `windows-installer-reinstall.log` | Old project/API/run/Artifact usable after same-EXE reinstall |
| `windows-installer-cleanup.json` | Final external cleanup state |
| `windows-launcher-final-matrix.json` | Candidate complete; release/cross-platform gates remain false |

The Inno download HEAD failures, download verification, three runtime privacy
sanitization failures, initial two-port validation failure, API quoting failure,
layout-cache classification failure, and regression-runner environment failures
are retained rather than overwritten or represented as successful attempts.

## Windows installer independent-audit blocker closure evidence (2026-08-04)

| Evidence | Result |
|---|---|
| `windows-minimum-version-check.json` | `MinVersion=10.0`; Windows 8.1 and earlier rejected |
| `windows-build-portability-tests.log` | D-drive, space-containing copy, unrelated cwd, missing identity files, and bad Wheel hash covered |
| `windows-locked-wheelhouse-tests.log` / `windows-lock-runtime-consistency.json` | 33/33 packages; no missing, unexpected, mismatch, or sdist |
| `windows-installer-privacy-tests.log` / `windows-installer-privacy-scan-final.json` | Generic Windows/Linux/macOS paths and credentials covered; final real hits 0 |
| `windows-launcher-redaction-tests.log` / `windows-server-log-redaction.json` | Dynamic install/project/data/temp paths and service traceback redacted |
| `windows-installer-rebuild.log` / `windows-installer-old-new-hash.json` | Inno 7.0.2 build exit 0; old/new hashes and size recorded |
| `windows-installer-input-manifest.json` / `windows-installer-file-hashes.json` | 1,852 installer inputs and SHA-256 chain |
| `windows-installed-files-final.json` / `windows-installed-runtime-final.json` | Installed hashes exact; embedded Python; no system Python, Node, or npm |
| `windows-launcher-first-run-final.json` / `windows-launcher-second-run-final.json` | Migration 005, health 200, and single-instance reuse |
| `windows-installed-api-final.json` / `windows-installed-spa-final.json` | Ten APIs and Chinese SPA passed |
| `windows-loopback-binding-final.json` / `windows-installer-network-isolation-final.json` | Only 127.0.0.1 listener; zero observed external connections |
| `windows-launcher-stop-final.json` | Graceful stop, process exit, and port release |
| `windows-installer-uninstall-final.log` / `windows-user-data-preservation-final.json` | Program removed; project, DB, and Artifact retained |
| `windows-installer-reinstall-final.log` | Reinstall and old-project readback passed |
| `windows-installer-closure-final-matrix.json` | Complete dynamic closure matrix passed |
| `windows-installer-regression-final.log` | 29 audit/release tests, Wheel gates, 18/18 verifier, compile/import/contracts |

Attempt-specific evidence retains the zero-byte transport/download contention,
sandbox HKCU registry ACL rollback, initial log-redaction failure, and uninstall
cleanup race. These failures are not represented as successful attempts.

## Windows installer second independent-audit closure (current checkpoint)

This section records the completed Codex second-closure result and supersedes
the incomplete checkpoint. Independent confirmation is still pending.

| Evidence | Current result |
|---|---|
| `windows-second-closure-baseline.json` | Formal Wheel and superseded EXE hashes, Windows/Python baseline, and exact 39-target RECORD failure |
| `windows-second-closure-failed-attempts.log` | Git/CIM/test-temp/delete/download failures retained without overwrite |
| `windows-platform-test-separation.json` | 8 cross-platform static checks, 1 no-PowerShell behavior check, 6 Windows execution checks |
| `windows-no-powershell-test.json` | 9 passed, 6 legitimate skips, 0 FileNotFoundError |
| `windows-ubuntu-ci-source-compatibility.json` | Source compatibility reported true; actual Ubuntu CI remains false |
| `windows-runtime-sanitizer-tests.log` | Binary/source/METADATA/docs immutable; only generated metadata cleanup permitted |
| `windows-runtime-record-integrity.json` / `windows-runtime-record-details.json` | 33 RECORD files, 1,785 rows, zero missing/hash/size/parse errors |
| `windows-runtime-wheel-provenance.json` / `windows-third-party-payload-immutability.json` | 1,711 third-party payload files byte-identical; modified count zero |
| `windows-runtime-sanitizer-scope.json` | Generated cache/metadata cleanup bounded; locked payload modification zero |
| `windows-runtime-layout-final.json` / `windows-lock-runtime-consistency-final.json` | Clean 1,823-file Runtime; 33/33 locked versions; zero sdist/direct URL/editable marker |
| `windows-installer-rebuild-final.log` / `windows-installer-old-new-hash-final.json` | Inno 7.0.2 compile passed; new EXE differs from rejected baseline |
| `windows-installer-input-manifest-final.json` / `windows-installer-file-hashes-final.json` | 1,824 audited installer inputs and SHA-256 chain |
| `windows-installer-privacy-scan-final.json` / `windows-upstream-provenance-paths.json` | Current-machine/user/credential/unclassified hits zero; verified upstream provenance classified |
| `windows-installed-runtime-final.json` / `windows-installed-files-final.json` | Embedded Python 3.13.2 and exact installed-file hashes; observed system Python/Node/npm zero |
| `windows-launcher-first-run-final.json` / `windows-launcher-second-run-final.json` | Migration 005 and single-instance PID/port/project/start reuse passed |
| `windows-installed-api-final.json` / `windows-installed-spa-final.json` | Ten APIs and Chinese SPA/current JS/CSS passed |
| `windows-loopback-binding-final.json` / `windows-network-isolation-final.json` | One 127.0.0.1 listener; external connection count zero |
| `windows-launcher-stop-final.json` | Stop succeeded; target gone and port released |
| `windows-installer-uninstall-final.log` / `windows-user-data-preservation-final.json` | Program removed; project, DB, Artifact, and run data retained |
| `windows-installer-reinstall-final.log` | Same-candidate reinstall and old-project readback passed |
| `windows-installer-second-closure-final-matrix.json` | Fresh external dynamic matrix passed |
| `windows-second-closure-tests-final.log` / `windows-audit-release-tests-final.log` | 92 Windows/closure tests plus 29 audit/release tests passed |
| `windows-static-regression-final.log` | compileall exit 0; imports 25/25; static contracts 17/17; Wheel preflight passed |
| `windows-evidence-integrity-final.json` | All freeze JSON parsed; exact local path, username, and credential-shape hits zero |
| `windows-audit-handoff-manifest.json` | Required paths/evidence present; JSON/hash/RECORD checks passed |

No archive was created. The full `.test-results/freeze` directory remains in
the project for independent handoff. The previous `b8103e...` EXE hash is
historical only. The current candidate hash is
`06e66a36b12a088ff1e2386056d79711134fcce6bcf1c19d5a7d293bd20e73c8`.

## CI workflow source closure evidence (2026-08-08)

All evidence is under `.test-results/ci`; the existing freeze evidence was not
overwritten.

| Evidence | Current result |
|---|---|
| `ci-baseline.json` | OS/toolchain plus frozen Wheel, EXE, and Runtime baseline |
| `ci-pytest-timeout-dependency.json` / `ci-uv-lock-validation.json` | 2.4.0 dev-only lock and registered timeout options |
| `ci-pyproject-semantic-diff.json` | One allowed dev delta; zero forbidden changes |
| `ci-windows-venv-path-validation.json` / `ci-installed-wheel-contract.json` | Cross-platform venv and isolation contract passed |
| `ci-workflow-contract-tests.log` | Four semantic workflow tests passed |
| `ci-local-installed-wheel.json` / `.log` | Frozen Wheel pip/import/CLI smoke passed |
| `ci-python-regression.log` | Unit, integration, process, and coverage gates passed |
| `ci-wheel-audit.log` / `ci-wheel-preflight.json` | Frozen Wheel gates passed without rebuild |
| `ci-import-check.json` / `ci-static-contracts.json` | 25/25 imports and 17/17 contracts passed |
| `ci-frontend-validation.log` / `ci-frontend-hashes.json` | CI frontend commands passed; content unchanged |
| `ci-github-context.json` / `ci-github-actions-runs.json` | Runtime blocked: no Git repository context |
| `ci-frozen-artifacts-before-after.json` | Wheel, EXE, and Runtime digests unchanged |
| `ci-failed-attempts.log` | Network, environment, temp ACL, audit-design, and timeout attempts retained |
| `ci-final-matrix.json` | Source closure complete; runtime verification false |
