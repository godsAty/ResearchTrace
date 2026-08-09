# Scikit-learn Classification Example

Trains a Random Forest or Gradient Boosting classifier on the built-in Iris dataset and emits ResearchTrace metrics.

## What it demonstrates

- scikit-learn model training with configurable hyperparameters
- Accuracy and F1 metrics via the `RTRACE_METRIC` protocol
- Confusion matrix plot saved as an artifact
- JSON metrics output

## Usage

```bash
rtrace run -- python examples/sklearn-classification/train.py --model rf --n_estimators 100
```

## Arguments

| Flag | Default | Description |
|------|---------|-------------|
| `--model` | rf | Model type: `rf` (Random Forest) or `gb` (Gradient Boosting) |
| `--n_estimators` | 100 | Number of tree estimators |
| `--max_depth` | 5 | Maximum tree depth |
| `--test_size` | 0.3 | Fraction of data held out for testing |
| `--seed` | 42 | Random seed |

## Outputs

- `output/metrics.json` — accuracy, F1, and run configuration
- `output/confusion_matrix.png` — heatmap (requires matplotlib)
