# Tenth Baseline — ResearchTrace

Date: 2026-07-16

## Real Test Results (auditor measured)

```
347 passed
5 failed
1 skipped
353 total
420.66 seconds
exit code = 1
```

## 5 Failures

1. `TestMetricDedup.test_same_step_different_source_prefers_explicit`
2. `TestMetricDedup.test_same_step_different_values_keeps_both_priorities`
3. `test_timeout_terminates_tree_and_preserves_output`
4. `test_posix_signal_interrupts_complete_group[SIGINT]`
5. `test_posix_signal_interrupts_complete_group[SIGTERM]`

## Environment

| Tool | Version |
|------|---------|
| Python | 3.10.12 |
| uv | 0.11.19 |
| Node.js | v22.22.3 |
| npm | 10.9.8 |
| git | 2.34.1 |
| psutil | 7.2.2 |

Network: DNS unreachable, PyPI 403. No pytest/ruff/mypy.

## Codex Fixes Preserved

- SPA path safety (static_paths.py)
- Run ID validation (RunIdentifier, RunResolver)
- Process tree (Windows Job Object, POSIX process groups)
- Release verifier (staging, SHA-256, fresh venv)

## Compileall: PASS
