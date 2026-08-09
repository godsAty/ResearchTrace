# Codex Preservation Check

Date: 2026-07-16

## SPA Security

- `src/researchtrace/api/static_paths.py` — Codex's path classification preserved
- `tests/unit/test_spa_security.py` — 19 tests preserved
- Old traversal attacks still blocked

## Run ID Validation

- `src/researchtrace/services/run_resolver.py` — Codex's RunIdentifier + RunResolver preserved
- `tests/unit/test_run_identifier.py` — 47 tests preserved
- SQL LIKE wildcard escaping preserved
- Structured error responses (400/404/409) preserved

## Process Tree

- `src/researchtrace/capture/process_runner.py` — Codex's Windows Job Object + POSIX process group preserved
- `tests/unit/test_process_runner.py` — Test file preserved (3 POSIX failures under investigation)
- `--timeout` CLI flag preserved

## Release Verifier

- `scripts/verify_release.py` — Codex's staging + fresh venv + SHA-256 design preserved
- `tests/unit/test_release_verifier.py` — 6 tests preserved

## Status

No Codex changes reverted. All four fixes integrated and preserved.
