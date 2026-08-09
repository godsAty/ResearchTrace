# Fourteenth Baseline — ResearchTrace

Date: 2026-07-17

## Test Results (auditor measured, split)

| Category | Result |
|----------|--------|
| Non-ProcessRunner unit | 332 passed, 1 failed |
| ProcessRunner non-stress | 9 passed, 1 skipped |
| ProcessRunner stress | exit 143 regression |
| Integration (init, run, notes, export) | 14 passed |
| API sequential | individual pass, sequential may stall |
| Full suite | exceeds 15 minutes |

## Three Red Lines Fixed This Session

### 1. Fake PNG extension bypass (SECURITY)
- Added `_MAGIC_SIGNATURES` dict for 18 binary formats
- Added `_validate_binary_format()` checking first 16 bytes
- fake.png with text content → METADATA_ONLY (blocked)
- Real PNG with valid magic → COPY_VERBATIM (allowed)

### 2. Legacy database safe rejection
- `_check_schema_compatibility()` checks runs columns, artifacts columns, evidence tables
- Incompatible schema → RuntimeError, init returns non-zero, DB not modified
- User gets clear message: backup path + "delete .researchtrace/ and re-init"

### 3. Config/DB name atomic sync
- `--name Alpha` then `--name Beta` → both DB and TOML file = "Beta"
- Added `self._write_config(config_path, config)` after explicit name update

## Doctor Safety (confirmed by auditor)
- Doctor --repair no longer auto-abandons running runs
- Reports "Owner-aware repair not yet implemented — manual review required"
- Correct safety downgrade

## Environment

Python 3.10.12, uv 0.11.19, Node v22.22.3, npm 10.9.8, git 2.34.1, psutil 7.2.2
Network: unreachable
