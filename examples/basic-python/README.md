# Basic Python Example

A minimal ResearchTrace example that generates noisy sine-wave data, computes regression metrics, and saves results.

## What it demonstrates

- Accepting `--seed` and `--scale` arguments for reproducibility
- The `RTRACE_METRIC` stdout protocol
- JSON and CSV artifact outputs
- Optional matplotlib plot (graceful fallback if not installed)

## Usage

```bash
rtrace run -- python examples/basic-python/run.py --seed 42 --scale 100
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--seed` | 42 | Random seed for deterministic output |
| `--scale` | 100 | Number of data samples |
| `--noise` | 0.1 | Gaussian noise standard deviation |

## Outputs

- `output/results.json` — summary metrics
- `output/data.csv` — per-sample data
- `output/plot.png` — scatter plot (requires matplotlib)
