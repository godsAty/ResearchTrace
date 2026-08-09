# ResearchTrace Wheel and Installed-Wheel Verification

**Verification date:** 2026-07-30  
**Platform:** Windows 10.0.19045, CPython 3.13.2  
**Scope:** local wheel build and execution outside the source checkout  
**Publication:** no PyPI upload and no formal release

## Conclusion

ResearchTrace `0.1.0` was built as one pure-Python wheel and installed into
fresh external virtual environments. Online and offline installed-wheel
verification covered import isolation, the `rtrace` entry point, project
initialization, an experiment run, package-internal Alembic migrations, real
loopback HTTP, key APIs, the Chinese/English production SPA, uninstall and
reinstall, and a wheel-only release-verifier run.

```text
wheel_built=codex_reported_true
wheel_metadata_verified=codex_reported_true
wheel_contents_verified=codex_reported_true
wheel_privacy_scan_verified=codex_reported_true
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
wheel_phase_status=codex_reported_completed
```

## Build and artifact

| Property | Value |
|---|---|
| Command | `uv build --wheel` |
| Build backend | `hatchling.build` |
| Build tool | uv 0.12.0 |
| Python | 3.13.2 |
| Artifact | `dist/researchtrace-0.1.0-py3-none-any.whl` |
| Size | 248,367 bytes |
| SHA-256 | `481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea` |
| sdist generated | No |

The first build attempt exited 2 because the sandbox denied the connection to
official PyPI while resolving Hatchling. The authorized retry used the same
wheel-only command and exited 0 naturally. Both attempts are retained.

## Wheel audit

The standard-library audit inspected 74 members.

| Check | Result |
|---|---|
| Archive duplicates or unsafe paths | 0 |
| Name / version | `researchtrace` / `0.1.0` |
| Requires-Python | Wheel serializes `<3.14,>=3.10`; semantically equal to declared `>=3.10,<3.14` |
| Runtime and optional requirements | Match `pyproject.toml` |
| Wheel-Version / purelib / tag | `1.0` / `true` / `py3-none-any` |
| Console script | `rtrace = researchtrace.cli.app:app` |
| Production SPA | `index.html`, one current JS, one current CSS |
| Localization | `lang=zh-CN`; Chinese and English bundle text present |
| Migrations | Package-internal `001` through `005`, environment, and template present |
| Forbidden files | 0 |
| Real credential-shaped values | 0 |
| Local-user path-shape values | 0 |
| RECORD | 74 rows; no missing, extra, duplicate, hash, or size error |

The privacy scan reports defensive string literals such as `ghp_`, `sk-`, and
`Bearer` only inside the package's redaction/policy modules. They are detection
rules, not token values. No value matching a real credential shape was found.
The audit now detects Windows `C:/Users/...`, Linux `/home/...`, and macOS
`/Users/...` path shapes, including `file://` forms. It no longer treats plain
words such as `root`, `user`, or `runner` as a username leak.

## Online installed-wheel verification

The online environment was created under a task-scoped external temporary
root. `PYTHONPATH` was unset, the working directory was outside the checkout,
and ResearchTrace was absent before installation.

```text
pip 24.3.1 -> 26.2
pip install <LOCAL_WHEEL>       exit 0; dependencies enabled
pip check                       exit 0
```

`researchtrace.__file__`, the static root, and the migration root all resolved
under `<TEMP>/online-venv/Lib/site-packages`. No `.pth`, egg-link, or PEP 660
editable marker referenced the checkout.

The installed CLI passed top-level and subcommand help. An invalid command
returned 1 with a readable error. `rtrace init` created the configuration,
SQLite database, and object store in an external project.

The installed CLI then ran `python demo.py`:

| Result | Value |
|---|---|
| Run status / exit | `succeeded` / 0 |
| Captured stdout | 3 finalized lines, 85 bytes |
| Captured stderr | 0 lines, 0 bytes |
| User artifacts | `artifact.txt`, `metrics.json` |
| Metrics | `accuracy=0.98`, `loss=0.02` |
| Database migration | Alembic `005` |
| Core tables | 22 tables including projects, runs, artifacts, metrics, and run_logs |
| Migration source | Installed package migration directory |

## HTTP, API, and SPA

The backend was started through installed `rtrace open`, bound only to
`127.0.0.1`, and given a free port and explicit startup/shutdown bounds.

- `/api/v1/health`, project, run list, run detail, artifact list, doctor,
  storage stats, privacy summary, and weekly report all returned 200.
- No checked endpoint returned 500 or an unexpected 4xx.
- `/openapi.json` returned 404; OpenAPI publication is not enabled and was not
  a required gate.
- `/` returned the exact installed `index.html` bytes.
- The current CSS and JavaScript assets returned 200 with the expected content
  types.
- The HTML declared `zh-CN`; current JavaScript contained both Chinese and
  English interface text.
- `vite.svg`, the obsolete bundle, and source maps were absent.
- An existing run detail route and a nonexistent SPA route both fell back to
  the installed index.

Windows `CTRL_BREAK_EVENT` shutdown produced server exit code 3. The port was
released and the parent/child process count after shutdown was zero.

## Uninstall, reinstall, and verifier

Uninstall removed the module, console executable, and distribution metadata.
The expected import and `pip show` checks returned nonzero. The same wheel hash
was then reinstalled with dependency handling enabled; `pip check`, import,
help, project reads, doctor, and five dedicated installed-wheel tests passed.

The release verifier gained an explicit `--wheel` mode so this phase would not
build an sdist. Its first run found that its own hashed-JavaScript regex rejected
a valid Vite base64url hyphen. The regex was fixed and covered by a regression
test. The final wheel-only online verifier passed:

```text
build_checks=1/1
installed_wheel_checks=15/15
security_checks=1/1
frontend_checks=1/1
```

## Offline installation

Official PyPI was used once to prepare an external wheelhouse containing 33
wheel files and no source archives. A second fresh virtual environment then
ran:

```text
pip install --no-index --find-links <WHEELHOUSE> <LOCAL_WHEEL>
pip check
```

Dependencies remained enabled; `--no-deps` was not used. Import, CLI help,
project initialization, a minimal experiment run, and run listing all exited 0.

## Source regression

| Gate | Result |
|---|---|
| `compileall` | exit 0 |
| Import checks | 25/25 |
| pytest | 722 passed, 23 pre-existing skips, 1 deprecation warning, exit 0 |
| Static contracts | 17/17 |
| Real-backend Journey | 95 passed, 1 skipped, 0 failed, exit 0 |

The Journey also retained its duplicate `export-manifest.json` warning and
Windows signal-style server exit 1; the port was released, residual processes
were zero, and its temporary project was removed.

## Independent-audit closure checkpoint

The unchanged Wheel was re-audited after replacing the account-dependent bare
username search. Before the change, simulated usernames reproduced 30 hits for
`root`, 6 for `user`, and 2 for `runner`; the original script returned 1 for
those simulated accounts. After the change, `root`, `user`, `runner`, the
redacted original Windows username, and `alice` all produced the same complete
audit result, zero local-user-path hits, zero credential hits, and derived exit
code 0.

The new audit-tool suite passed 19/19 after an initial system-temp ACL setup
failure was retained separately. Release Verifier unit tests passed 10/10.
The current Wheel-only verifier command was not run in this closure round:
source inspection confirms that `--wheel` necessarily invokes
`python -m pip install`, while this round explicitly prohibits `pip install`.
The earlier successful installed-wheel verifier evidence remains present, but
is not represented as a new execution.

```text
wheel_audit_tool_determinism=codex_reported_true
wheel_audit_false_positive_regression=codex_reported_true
wheel_audit_real_path_detection=codex_reported_true
wheel_hash_unchanged=true
wheel_closure_status=codex_reported_partial
wheel_only_release_verifier_current_run=false
wheel_phase_ready_for_independent_recheck=false
launcher_phase_candidate=false
```

### Authorized continuation on 2026-08-01

The current Wheel-only verifier was subsequently authorized against official
PyPI and ran in a fresh source-external environment. It passed 18/18 checks:
build 1/1, installed-wheel 15/15, security 1/1, and frontend 1/1. It exited 0
naturally, the Wheel hash remained unchanged, and the external venv, report,
process temp, and pip cache were deleted.

Final targeted regressions passed 19/19 for the audit tool and 10/10 for the
Release Verifier. The five simulated usernames still produced identical audit
results. Cleanup removed the three authorized source-adjacent `__pycache__`
roots, but ordinary deletion of `.pytest_cache`, `.test-tmp-wheel-audit`, and
`.test-tmp-release-verifier` failed with `UnauthorizedAccessException`. ACLs
and ownership were not changed, so closure remains partial.

```text
wheel_only_release_verifier_current_run=true
wheel_only_release_verifier_passed=true
wheel_closure_cleanup_complete=false
wheel_closure_status=codex_reported_partial
wheel_phase_ready_for_independent_recheck=false
launcher_phase_candidate=false
```

## Evidence

Machine-readable and text evidence is indexed in
`docs/FINAL_AUDIT_EVIDENCE_INDEX.md` and stored under
`.test-results/freeze/`. Evidence uses relative or redacted paths and does not
contain the external temporary root, local username, or credential values.

## Final cleanup

The online and offline virtual environments, both external projects, the
wheelhouse, temporary uv tool/cache, verifier reports, pytest roots, temporary
databases, and generated artifacts were removed. Final read-only counts are:

```text
external_verification_roots=0
source_node_modules=0
source_venvs=0
source_python_cache_directories=0
source_pyc_files=0
source_test_cache_directories=0
source_archives=0
known_residual_processes=0
known_server_port_accepting=false
dist_files=1
dist_wheels=1
```

## Scope boundaries

This verification does not claim PyPI publication, formal release readiness,
browser automation, POSIX completeness, Linux/macOS installed-wheel support,
or cross-platform verification.

```text
frontend_production_dependency_security_gate=
    codex_reported_conditional_risk_acceptance_for_pre_wheel
frontend_browser_journey_verified=false
cross_platform_verified=false
ci_runtime_verified=false
release_ready=false
```
