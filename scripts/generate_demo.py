"""Generate demo data for ResearchTrace.

Creates a disposable demo project with several runs, notes, tags, and a weekly report.
Leaves the project ready for 'rtrace open'.

Usage:
    python scripts/generate_demo.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_cmd(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    """Run a command and return the result."""
    print(f"  > {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"  STDERR: {result.stderr}")
    return result


def main():
    demo_dir = Path(tempfile.mkdtemp(prefix="rtrace_demo_"))
    print(f"Creating demo project at: {demo_dir}")

    # Initialize git repo
    run_cmd(["git", "init"], demo_dir)
    run_cmd(["git", "config", "user.email", "demo@researchtrace.local"], demo_dir)
    run_cmd(["git", "config", "user.name", "Demo User"], demo_dir)

    # Initialize ResearchTrace
    print("\n1. Initializing ResearchTrace project...")
    run_cmd(["rtrace", "init"], demo_dir)

    # Create example scripts
    examples_dir = Path(__file__).parent.parent / "examples"

    # Run 1: Basic Python (successful)
    print("\n2. Running basic Python experiment...")
    run_cmd([sys.executable, str(examples_dir / "basic-python" / "run.py"), "--seed", "42", "--scale", "50"], demo_dir, check=False)

    # Run 2: Basic Python with different seed
    print("\n3. Running with different seed...")
    run_cmd([sys.executable, str(examples_dir / "basic-python" / "run.py"), "--seed", "123", "--scale", "100"], demo_dir, check=False)

    # Run 3: Failing experiment
    print("\n4. Running failing experiment...")
    run_cmd([sys.executable, str(examples_dir / "failing-experiment" / "train.py")], demo_dir, check=False)

    # Run 4: Optimization experiment
    print("\n5. Running optimization experiment...")
    run_cmd([sys.executable, str(examples_dir / "optimization-experiment" / "optimize.py"), "--lr", "0.001", "--iterations", "100"], demo_dir, check=False)

    # List runs
    print("\n6. Listing runs...")
    run_cmd(["rtrace", "list"], demo_dir, check=False)

    # Generate weekly report
    print("\n7. Generating weekly report...")
    run_cmd(["rtrace", "report", "weekly"], demo_dir, check=False)

    print(f"\n{'='*60}")
    print(f"Demo project ready at: {demo_dir}")
    print(f"\nTo explore:")
    print(f"  cd {demo_dir}")
    print(f"  rtrace list")
    print(f"  rtrace open")
    print(f"\nTo clean up: rm -rf {demo_dir}")


if __name__ == "__main__":
    main()
