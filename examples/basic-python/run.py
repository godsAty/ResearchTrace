"""Basic Python example for ResearchTrace.

Demonstrates:
- Accepting seed and scale arguments
- Deterministic calculation
- RTRACE_METRIC protocol
- JSON and CSV outputs
- A small plot

Usage:
    rtrace run -- python examples/basic-python/run.py --seed 42 --scale 100
"""
import argparse
import csv
import json
import math
import random
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Basic ResearchTrace example")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--scale", type=int, default=100, help="Number of samples")
    parser.add_argument("--noise", type=float, default=0.1, help="Noise level")
    args = parser.parse_args()

    # Deterministic calculation
    random.seed(args.seed)
    data = []
    for i in range(args.scale):
        x = i / args.scale
        y = math.sin(2 * math.pi * x) + random.gauss(0, args.noise)
        data.append({"x": x, "y": y, "predicted": math.sin(2 * math.pi * x)})

    # Compute metrics
    mse = sum((d["y"] - d["predicted"]) ** 2 for d in data) / len(data)
    mae = sum(abs(d["y"] - d["predicted"]) for d in data) / len(data)
    r_squared = 1 - mse / (sum((d["y"] - sum(dd["y"] for dd in data) / len(data)) ** 2 for d in data) / len(data))

    # Emit RTRACE_METRIC protocol lines
    print(f'RTRACE_METRIC {{"name":"mse","value":{mse:.6f},"step":1,"unit":"squared_error"}}')
    print(f'RTRACE_METRIC {{"name":"mae","value":{mae:.6f},"step":1,"unit":"absolute_error"}}')
    print(f'RTRACE_METRIC {{"name":"r_squared","value":{r_squared:.6f},"step":1,"unit":"ratio"}}')
    print(f'RTRACE_METRIC {{"name":"samples","value":{len(data)},"step":1}}')
    print(f'RTRACE_METRIC {{"name":"noise_level","value":{args.noise},"step":1}}')

    # Save results as JSON
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    results = {
        "seed": args.seed,
        "scale": args.scale,
        "noise": args.noise,
        "mse": mse,
        "mae": mae,
        "r_squared": r_squared,
        "data_points": len(data),
    }
    with open(output_dir / "results.json", "w") as f:
        json.dump(results, f, indent=2)

    # Save data as CSV
    with open(output_dir / "data.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["x", "y", "predicted"])
        writer.writeheader()
        writer.writerows(data)

    # Create a simple plot (text-based if matplotlib unavailable)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(8, 5))
        xs = [d["x"] for d in data]
        ys = [d["y"] for d in data]
        preds = [d["predicted"] for d in data]
        ax.scatter(xs, ys, alpha=0.6, label="Observed", s=10)
        ax.plot(xs, preds, "r-", label="Predicted", linewidth=2)
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.set_title(f"Seed={args.seed}, Scale={args.scale}, Noise={args.noise}")
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.savefig(output_dir / "plot.png", dpi=100, bbox_inches="tight")
        plt.close(fig)
        print(f"Plot saved to {output_dir / 'plot.png'}")
    except ImportError:
        print("matplotlib not available, skipping plot generation")

    print(f"\nResults: MSE={mse:.6f}, MAE={mae:.6f}, R²={r_squared:.6f}")


if __name__ == "__main__":
    main()
