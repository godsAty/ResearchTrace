# Eleventh Baseline — ResearchTrace

Date: 2026-07-16

## Real Test Results (auditor measured)

```
387 collected
383 passed
3 failed
1 skipped
418.80 seconds
exit code = 1
```

## 3 Failures

1. `test_timeout_terminates_tree_and_preserves_output` — cleanup delay causes 5.03s > 4s assertion
2. `test_posix_signal_interrupts_complete_group[2]` — helper script syntax error (READY never sent)
3. `test_posix_signal_interrupts_complete_group[15]` — same root cause

## Root Causes (from auditor)

- Helper uses one-line `python -c` with `if run_line_buffering:` — `sys.run_line_buffering` doesn't exist, condition is False, READY never sent
- timeout test cleanup has SIGTERM 1s + SIGKILL 2s grace periods, total exceeds 4s assertion
- SIGINT recorded as exit_code=-15 instead of 130

## Artifact Privacy Bypasses (confirmed)

| File | Leak |
|------|------|
| small.json (<1MB) | Token enters object store + Export (classified as RESEARCH, skips scan) |
| large.txt (>1MB) | Token enters object store + Export (scan returns False, treated as CLEAN) |
| result.csv | Token enters object store + Export (classified as RESEARCH, no scan) |

## Doctor SQLite Error

```
'str' object has no attribute 'tzinfo'
```

SQLite returns created_at as string, code calls `.tzinfo` on it.

## Environment

Python 3.10.12, uv 0.11.19, Node v22.22.3, npm 10.9.8, git 2.34.1, psutil 7.2.2
Network: unreachable. No pytest/ruff/mypy available locally.
