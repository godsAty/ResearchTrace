"""Build script for ResearchTrace.

Installs/verifies frontend dependencies, builds frontend, copies to Python package,
builds the wheel.

Usage:
    python scripts/build.py
"""
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).parent.parent
WEB_DIR = ROOT / "web"
STATIC_DIR = ROOT / "src" / "researchtrace" / "static"


def run(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    print(f"  > {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(cwd), check=check)


def main():
    print("=== ResearchTrace Build Script ===\n")

    # Step 1: Check Node.js
    print("1. Checking Node.js...")
    try:
        run(["node", "--version"])
    except FileNotFoundError:
        print("ERROR: Node.js not found. Install Node.js 18+ to build the frontend.")
        sys.exit(1)

    # Step 2: Install frontend dependencies
    print("\n2. Installing frontend dependencies...")
    run(["npm", "ci"], cwd=WEB_DIR)

    # Step 3: Frontend lint
    print("\n3. Running frontend lint...")
    run(["npm", "run", "lint"], cwd=WEB_DIR)

    # Step 4: Frontend type check
    print("\n4. Running frontend type check...")
    run(["npm", "run", "typecheck"], cwd=WEB_DIR)

    # Step 5: Frontend tests
    print("\n5. Running frontend tests...")
    run(["npm", "test"], cwd=WEB_DIR)

    # Step 6: Build frontend
    print("\n6. Building frontend...")
    run(["npm", "run", "build"], cwd=WEB_DIR)

    # Step 7: Verify static files
    print("\n7. Verifying static assets...")
    index = STATIC_DIR / "index.html"
    if not index.exists():
        print(f"  X {index.relative_to(ROOT)} missing!")
        sys.exit(1)

    content = index.read_text(encoding="utf-8")
    if "Frontend not built" in content:
        print("  X index.html is still a placeholder!")
        sys.exit(1)

    # Check for JS/CSS bundles
    assets_dir = STATIC_DIR / "assets"
    js_files = list(assets_dir.glob("*.js")) if assets_dir.exists() else []
    css_files = list(assets_dir.glob("*.css")) if assets_dir.exists() else []

    if not js_files:
        print("  X No JS bundles found in static/assets/")
        sys.exit(1)

    if not css_files:
        print("  X No CSS bundles found in static/assets/")
        sys.exit(1)

    print(f"  OK {index.relative_to(ROOT)} exists")
    print(f"  OK {len(js_files)} JS bundle(s), {len(css_files)} CSS bundle(s)")

    # Step 8: Build Python wheel
    print("\n8. Building Python wheel...")
    try:
        run([sys.executable, "-m", "build"])
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("  Trying with pip install build...")
        run([sys.executable, "-m", "pip", "install", "build", "--quiet"])
        run([sys.executable, "-m", "build"])

    # Step 9: Verify wheel
    dist = ROOT / "dist"
    wheels = list(dist.glob("*.whl"))
    if wheels:
        print(f"\n  OK Wheel created: {wheels[0].name}")
    else:
        print("\n  FAIL No wheel found in dist/")
        sys.exit(1)

    print("\n=== Build Complete ===")


if __name__ == "__main__":
    main()
