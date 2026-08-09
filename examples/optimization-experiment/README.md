# Optimization Experiment Example

Gradient descent on the Rosenbrock function -- a classic optimization benchmark with a narrow curved valley.

## What it demonstrates

- CPU-only optimization loop with configurable learning rate and iterations
- Runtime tracking via the `RTRACE_METRIC` protocol
- Convergence history saved as a JSON artifact
- No external dependencies beyond the standard library

## Usage

```bash
rtrace run -- python examples/optimization-experiment/optimize.py --lr 0.01 --iterations 200
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--lr` | 0.001 | Gradient descent learning rate |
| `--iterations` | 500 | Number of optimization steps |
| `--start_x` | -1.0 | Initial x coordinate |
| `--start_y` | 1.0 | Initial y coordinate |

## Outputs

- `output/optimization_results.json` — final objective, coordinates, runtime
