"""Installer input and Inno Setup policy checks."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parents[2]
PACKAGING = ROOT / "packaging" / "windows"


def test_inno_setup_is_per_user_and_preserves_user_data() -> None:
    text = (PACKAGING / "researchtrace.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in text
    assert "{localappdata}\\Programs\\ResearchTrace" in text
    assert "ArchitecturesAllowed=x64compatible" in text
    assert "MinVersion=10.0" in text
    assert "MinVersion=6.1sp1" not in text
    assert "ResearchTrace\\launcher-state.json" not in text
    assert 'Type: filesandordirs; Name: "{app}\\runtime"' in text
    assert "{localappdata}\\ResearchTrace" not in text.split("[UninstallDelete]", 1)[1]
    assert "ResearchTrace Projects" not in text.split("[UninstallDelete]", 1)[1]
    forbidden = [
        "ChangesEnvironment=yes",
        "0.0.0.0",
        "netsh",
        "Windows Service",
        "runascurrentuser",
    ]
    assert not any(value in text for value in forbidden)


def test_minimum_windows_version_rejects_windows_81_and_earlier() -> None:
    text = (PACKAGING / "researchtrace.iss").read_text(encoding="utf-8")
    setup = text.split("[Setup]", 1)[1].split("[Languages]", 1)[0]
    values = [
        line.split("=", 1)[1].strip()
        for line in setup.splitlines()
        if line.startswith("MinVersion=")
    ]
    assert values == ["10.0"]


def test_installer_shortcuts_and_optional_desktop_entry() -> None:
    text = (PACKAGING / "researchtrace.iss").read_text(encoding="utf-8")
    assert "{group}\\ResearchTrace" in text
    assert "{group}\\停止ResearchTrace" in text
    assert "{group}\\卸载ResearchTrace" in text
    assert "Flags: unchecked" in text
    assert "Tasks: desktopicon" in text


def test_manifest_contains_only_runtime_input() -> None:
    manifest = json.loads(
        (PACKAGING / "installer-file-manifest.json").read_text(encoding="utf-8-sig")
    )
    if "files" not in manifest:
        assert manifest["status"] == "generated-during-build"
        return
    paths = [item["path"].lower() for item in manifest["files"]]
    forbidden = ["docs/internal/", ".git/", ".test-results/", "node_modules/", "web/src/"]
    assert not any(marker in path for path in paths for marker in forbidden)
    assert all(
        path.startswith("lib/site-packages/")
        for path in paths
        if "/tests/" in path or "/demos/" in path
    )
