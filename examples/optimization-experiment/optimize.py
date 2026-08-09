"""Optimization experiment example for ResearchTrace.

A small CPU-only gradient descent optimization.
Records objective value, runtime, and iteration count.

Usage:
    rtrace run -- python examples/optimization-experiment/optimize.py --lr 0.01 --iterations 200
"""
import argparse
import json
import time
from pathlib import Path


def rosenbrock(x, y):
    """Rosenbrock function (minimum at x=1, y=1)."""
    return (1 - x) ** 2 + 100 * (y - x ** 2) ** 2


def rosenbrock_grad(x, y):
    """Gradient of the Rosenbrock function."""
    dx = -2 * (1 - x) + 200 * (y - x ** 2) * (-2 * x)
    dy = 200 * (y - x ** 2)
    return dx, dy


def main():
    parser = argparse.ArgumentParser(description="Optimization example")
    parser.add_argument("--lr", type=float, default=0.001, help="Learning rate")
    parser.add_argument("--iterations", type=int, default=500, help="Number of iterations")
    parser.add_argument("--start_x", type=float, default=-1.0, help="Starting x")
    parser.add_argument("--start_y", type=float, default=1.0, help="Starting y")
    args = parser.parse_args()

    x, y = args.start_x, args.start_y
    start_time = time.time()
    history = []

    for i in range(args.iterations):
        obj = rosenbrock(x, y)
        dx, dy = rosenbrock_grad(x, y)
        x -= args.lr * dx
        y -= args.lr * dy

        history.append({"iteration": i, "x": x, "y": y, "objective": obj})

        if i % 50 == 0:
            print(f"Iteration {i:4d}: obj={obj:.6f}, x={x:.4f}, y={y:.4f}")

    elapsed = time.time() - start_time
    final_obj = rosenbrock(x, y)

    # Emit metrics
    print(f'\nRTRACE_METRIC {{"name":"final_objective","value":{final_obj:.8f},"step":{args.iterations}}}')
    print(f'RTRACE_METRIC {{"name":"runtime_seconds","value":{elapsed:.3f},"step":1,"unit":"seconds"}}')
    print(f'RTRACE_METRIC {{"name":"iterations","value":{args.iterations},"step":1}}')
    print(f'RTRACE_METRIC {{"name":"learning_rate","value":{args.lr},"step":1}}')
    print(f'RTRACE_METRIC {{"name":"final_x","value":{x:.6f},"step":{args.iterations}}}')
    print(f'RTRACE_METRIC {{"name":"final_y","value":{y:.6f},"step":{args.iterations}}}')

    # Save results
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    with open(output_dir / "optimization_results.json", "w") as f:
        json.dump({
            "final_objective": final_obj,
            "final_x": x,
            "final_y": y,
            "iterations": args.iterations,
            "learning_rate": args.lr,
            "runtime_seconds": elapsed,
        }, f, indent=2)

    print(f"\nFinal: x={x:.6f}, y={y:.6f}, objective={final_obj:.8f}")
    print(f"Runtime: {elapsed:.3f}s")


if __name__ == "__main__":
    main()
