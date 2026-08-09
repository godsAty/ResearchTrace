# Failing Experiment Example

Demonstrates that ResearchTrace captures partial results even when an experiment crashes mid-run.

## What it demonstrates

- Emitting `RTRACE_METRIC` lines before a failure
- Saving partial artifacts (loss history) before crash
- Non-zero exit code is recorded, not discarded
- Partial logs and metrics remain inspectable via `rtrace show`

## Usage

```bash
rtrace run -- python examples/failing-experiment/train.py
```

The script intentionally exits with code 1 after emitting three epochs of loss metrics.

## Outputs

- `output/partial_results.json` — epochs completed and loss history
- Stderr contains the simulated CUDA OOM error
