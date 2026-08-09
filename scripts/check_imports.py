"""Check that all ResearchTrace modules can be imported.

Run: PYTHONPATH=src python scripts/check_imports.py
"""
from __future__ import annotations
import sys
import importlib

MODULES = [
    "researchtrace",
    "researchtrace.domain.enums",
    "researchtrace.domain.models",
    "researchtrace.config.settings",
    "researchtrace.exceptions",
    "researchtrace.storage.database",
    "researchtrace.storage.object_store",
    "researchtrace.storage.repositories",
    "researchtrace.capture.git_collector",
    "researchtrace.capture.env_collector",
    "researchtrace.capture.fs_collector",
    "researchtrace.capture.process_runner",
    "researchtrace.capture.resource_monitor",
    "researchtrace.security.redactor",
    "researchtrace.metrics.extractors",
    "researchtrace.metrics.registry",
    "researchtrace.plugins",
    "researchtrace.reporting.weekly_report",
    "researchtrace.services.project_service",
    "researchtrace.services.run_service",
    "researchtrace.services.doctor_service",
    "researchtrace.services.export_service",
    "researchtrace.cli.app",
    "researchtrace.api.schemas",
    "researchtrace.api.app",
]

def main() -> int:
    failed = 0
    passed = 0
    for mod in MODULES:
        try:
            importlib.import_module(mod)
            passed += 1
            print(f"  OK  {mod}")
        except Exception as e:
            failed += 1
            print(f"  FAIL {mod}: {e.__class__.__name__}: {e}")

    print(f"\n{passed} passed, {failed} failed out of {len(MODULES)}")
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
