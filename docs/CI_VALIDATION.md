# CI validation

## Result

The CI workflow source closure is complete. GitHub Actions runtime verification
is pending because this project directory is not a Git repository and `gh` is
not installed. No repository was initialized and no remote operation was
attempted.

## Dependency closure

`pytest-timeout==2.4.0` is locked in `dependency-groups.dev`. It is not a
runtime dependency and is intentionally not an optional extra: adding it to the
extra would change the frozen Wheel metadata and require a prohibited rebuild.
`uv lock --check` passes, both `--timeout` and `--timeout-method` are registered,
and the controlled smoke test passes.

## Installed-Wheel workflow

The `installed-wheel` matrix retains Ubuntu, macOS, and Windows. A cross-platform
Python action step uses `RUNNER_TEMP`, selects `Scripts/python.exe` and
`Scripts/rtrace.exe` on Windows, and `bin/python` and `bin/rtrace` on POSIX. It
requires exactly one `dist/*.whl`, runs `pip check`, verifies an isolated import,
and runs `rtrace --help`, `init`, and `doctor --json` without suppressing errors.

## Local validation

- Workflow contracts: 4 passed.
- Installed frozen Wheel: pip check, isolated import, help, init, and doctor passed.
- Unit: 482 passed, 4 skipped.
- Integration: 346 passed, 16 skipped.
- Process non-stress: 8 passed, 3 skipped, 1 deselected.
- Coverage: 828 passed, 20 skipped; 70.52 percent.
- Imports: 25/25; static contracts: 17/17.
- Audit/release target suite: 38 passed; Wheel audit and preflight passed.
- Frontend: lint (0 errors, 36 warnings), typecheck, 126 tests, and build passed.

Warnings are retained in `.test-results/ci`; no source assertion or warning was
hidden. Frozen Wheel, installer, Runtime, frontend source, lockfile, and built
static content hashes are unchanged.

## Runtime boundary

`ci_runtime_verified=false` and
`github_actions_runtime_verification=blocked_no_git_repository_context`.
CI source closure complete; GitHub Actions runtime verification pending.
