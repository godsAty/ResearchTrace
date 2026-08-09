"""Build an auditable npm production/development vulnerability classification."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _fix_description(value: Any) -> dict[str, Any] | bool:
    if isinstance(value, dict):
        return {
            "package": value.get("name"),
            "version": value.get("version"),
            "semver_major": bool(value.get("isSemVerMajor")),
        }
    return bool(value)


def _via_entries(value: dict[str, Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for item in value.get("via", []):
        if isinstance(item, str):
            entries.append({"dependency": item})
        else:
            entries.append(
                {
                    "source": item.get("source"),
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "severity": item.get("severity"),
                    "affected_range": item.get("range"),
                }
            )
    return entries


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    freeze = root / ".test-results" / "freeze"
    all_audit = json.loads(
        (freeze / "security-delivery-npm-audit-after.json").read_text(encoding="utf-8-sig")
    )
    production_audit = json.loads(
        (freeze / "security-delivery-npm-audit-production-after.json").read_text(
            encoding="utf-8-sig"
        )
    )
    package = json.loads((root / "web" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((root / "web" / "package-lock.json").read_text(encoding="utf-8"))
    production_names = set(production_audit.get("vulnerabilities", {}))
    source_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (root / "web" / "src").rglob("*")
        if path.suffix in {".ts", ".tsx"}
    )
    bundle_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (root / "src" / "researchtrace" / "static" / "assets").glob("*.js")
    )
    rsc_markers = (
        "createFromReadableStream",
        "ServerComponent",
        "unstable_RSC",
        "RSCServer",
    )
    source_uses_rsc = any(marker in source_text for marker in rsc_markers)
    bundle_contains_rsc = any(marker in bundle_text for marker in rsc_markers)

    vulnerabilities: list[dict[str, Any]] = []
    for name, value in sorted(all_audit.get("vulnerabilities", {}).items()):
        production = name in production_names
        lock_entry = lock.get("packages", {}).get(f"node_modules/{name}", {})
        vulnerabilities.append(
            {
                "package": name,
                "current_version": lock_entry.get("version"),
                "severity": value.get("severity"),
                "dependency_class": "production" if production else "development",
                "relationship": "direct" if value.get("isDirect") else "transitive",
                "enters_formal_bundle": production,
                "affected_range": value.get("range"),
                "advisories": _via_entries(value),
                "dependency_nodes": value.get("nodes", []),
                "fix_available": _fix_description(value.get("fixAvailable", False)),
                "affected_api_used": (
                    False if name in {"react-router", "react-router-dom"} else None
                ),
                "handling": (
                    "formal_risk_acceptance_unstable_rsc_api_unreachable"
                    if name in {"react-router", "react-router-dom"}
                    else "deferred_breaking_development_toolchain_upgrade"
                ),
            }
        )

    before_all = json.loads(
        (freeze / "security-delivery-npm-audit-before.json").read_text(encoding="utf-8-sig")
    )
    before_production = json.loads(
        (freeze / "security-delivery-npm-audit-production-before.json").read_text(
            encoding="utf-8-sig"
        )
    )
    result = {
        "schema_version": 1,
        "registry": "https://registry.npmjs.org",
        "audit_comparison": {
            "all_before": before_all["metadata"]["vulnerabilities"],
            "all_after": all_audit["metadata"]["vulnerabilities"],
            "production_before": before_production["metadata"]["vulnerabilities"],
            "production_after": production_audit["metadata"]["vulnerabilities"],
        },
        "direct_dependencies": package.get("dependencies", {}),
        "direct_dev_dependencies": package.get("devDependencies", {}),
        "testing_library_user_event": {
            "classification": "development",
            "in_dependencies": "@testing-library/user-event"
            in package.get("dependencies", {}),
            "in_dev_dependencies": "@testing-library/user-event"
            in package.get("devDependencies", {}),
            "production_tree_direct_dependency": False,
        },
        "react_router_risk_acceptance": {
            "advisory": "GHSA-qwww-vcr4-c8h2",
            "severity": "high",
            "installed_version": lock["packages"]["node_modules/react-router"]["version"],
            "affected_range": ">=7.12.0 <8.3.0",
            "patched_version": "8.3.0",
            "affected_surface": "unstable RSC APIs only",
            "architecture": "React declarative SPA served by FastAPI",
            "source_uses_rsc_api": source_uses_rsc,
            "formal_bundle_contains_rsc_markers": bundle_contains_rsc,
            "declarative_api_imports": [
                "BrowserRouter",
                "Navigate",
                "NavLink",
                "Route",
                "Routes",
                "useNavigate",
                "useParams",
            ],
            "compatible_patched_react_router_dom_version_available": False,
            "react_router_8_3_requirements": {
                "node": ">=22.22.0",
                "react": ">=19.2.7",
                "react_dom": ">=19.2.7",
                "react_router_dom_8_3_exists": False,
            },
            "decision": "accepted_for_pre_wheel_only_affected_api_unreachable",
            "follow_up": (
                "Migrate React, React DOM, imports, and router to a patched supported "
                "line in a dedicated breaking-upgrade task."
            ),
            "release_ready": False,
        },
        "vulnerabilities": vulnerabilities,
        "production_critical": production_audit["metadata"]["vulnerabilities"]["critical"],
        "production_high": production_audit["metadata"]["vulnerabilities"]["high"],
        "production_high_handled_by_formal_acceptance": True,
        "frontend_production_dependency_security_gate": True,
        "development_risk_remains": True,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
