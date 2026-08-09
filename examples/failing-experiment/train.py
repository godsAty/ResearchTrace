"""Failing experiment example for ResearchTrace.

Demonstrates that failed experiments remain valuable and inspectable.
Emits partial metrics, creates a partial artifact, then exits with non-zero status.

Usage:
    rtrace run -- python examples/failing-experiment/train.py
"""
import json
import sys
from pathlib import Path

print("Starting experiment...")
print("Loading data...")

# Emit partial metrics before failure
print('RTRACE_METRIC {"name":"data_loaded","value":1,"step":1}')
print('RTRACE_METRIC {"name":"samples","value":1000,"step":1}')

print("Preprocessing complete.")
print("Starting training...")

# Create partial artifact
output_dir = Path("output")
output_dir.mkdir(exist_ok=True)

partial_results = {
    "status": "partial",
    "epochs_completed": 3,
    "loss_history": [0.95, 0.82, 0.71],
}
with open(output_dir / "partial_results.json", "w") as f:
    json.dump(partial_results, f, indent=2)

print("Epoch 1/10: loss=0.9500")
print("Epoch 2/10: loss=0.8200")
print("Epoch 3/10: loss=0.7100")

# Emit partial training metrics
print('RTRACE_METRIC {"name":"loss","value":0.95,"step":1}')
print('RTRACE_METRIC {"name":"loss","value":0.82,"step":2}')
print('RTRACE_METRIC {"name":"loss","value":0.71,"step":3}')

# Simulate failure
print("ERROR: CUDA out of memory. Tried to allocate 2.00 GiB", file=sys.stderr)
print("ERROR: Training crashed at epoch 3 of 10", file=sys.stderr)

sys.exit(1)
