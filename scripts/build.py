"""Build script for ResearchTrace.

Installs/verifies frontend dependencies, builds frontend, copies to Python package,
builds the wheel.

Usage:
    python scripts/build.py
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_ROOT = Path(__file__).resolve().parents[1]
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from scripts.canonical_git_source import (  # noqa: E402, I001
    export_canonical_source,
    require_formal_release_state,
)


ROOT = SCRIPT_ROOT


def run(cmd: list[str], cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    print(f"  > {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(cwd), check=check)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    arguments = parser.parse_args()
    require_formal_release_state(ROOT, arguments.source_commit)
    with tempfile.TemporaryDirectory(prefix="researchtrace-build-") as temporary:
        work_root = Path(temporary).resolve()
        build_root = work_root / "canonical-source"
        export_canonical_source(
            ROOT,
            arguments.source_commit,
            build_root,
            manifest_path=work_root / "canonical-source-manifest.json",
        )
        return _build(build_root)


def _build(build_root: Path) -> int:
    web_dir = build_root / "web"
    static_dir = build_root / "src" / "researchtrace" / "static"
    print("=== ResearchTrace Build Script ===\n")

    # Step 1: Check Node.js
    print("1. Checking Node.js...")
    try:
        run(["node", "--version"], cwd=build_root)
    except FileNotFoundError:
        print("ERROR: Node.js not found. Install Node.js 18+ to build the frontend.")
        return 1

    # Step 2: Install frontend dependencies
    print("\n2. Installing frontend dependencies...")
    run(["npm", "ci"], cwd=web_dir)

    # Step 3: Frontend lint
    print("\n3. Running frontend lint...")
    run(["npm", "run", "lint"], cwd=web_dir)

    # Step 4: Frontend type check
    print("\n4. Running frontend type check...")
    run(["npm", "run", "typecheck"], cwd=web_dir)

    # Step 5: Frontend tests
    print("\n5. Running frontend tests...")
    run(["npm", "test"], cwd=web_dir)

    # Step 6: Build frontend
    print("\n6. Building frontend...")
    run(["npm", "run", "build"], cwd=web_dir)

    # Step 7: Verify static files
    print("\n7. Verifying static assets...")
    index = static_dir / "index.html"
    if not index.exists():
        print(f"  X {index.relative_to(build_root)} missing!")
        return 1

    content = index.read_text(encoding="utf-8")
    if "Frontend not built" in content:
        print("  X index.html is still a placeholder!")
        return 1

    # Check for JS/CSS bundles
    assets_dir = static_dir / "assets"
    js_files = list(assets_dir.glob("*.js")) if assets_dir.exists() else []
    css_files = list(assets_dir.glob("*.css")) if assets_dir.exists() else []

    if not js_files:
        print("  X No JS bundles found in static/assets/")
        return 1

    if not css_files:
        print("  X No CSS bundles found in static/assets/")
        return 1

    print(f"  OK {index.relative_to(build_root)} exists")
    print(f"  OK {len(js_files)} JS bundle(s), {len(css_files)} CSS bundle(s)")

    # Step 8: Build Python wheel
    print("\n8. Building Python wheel...")
    try:
        run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(ROOT / "dist")],
            cwd=build_root,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("  Trying with pip install build...")
        run([sys.executable, "-m", "pip", "install", "build", "--quiet"], cwd=build_root)
        run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(ROOT / "dist")],
            cwd=build_root,
        )

    # Step 9: Verify wheel
    dist = ROOT / "dist"
    wheels = list(dist.glob("*.whl"))
    if wheels:
        print(f"\n  OK Wheel created: {wheels[0].name}")
    else:
        print("\n  FAIL No wheel found in dist/")
        return 1

    print("\n=== Build Complete ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
