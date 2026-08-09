"""Regression tests for the SPA/static security boundary."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

import researchtrace.api.app as app_module
from researchtrace.api.app import create_app
from researchtrace.api.static_paths import StaticPathKind, resolve_static_request
from researchtrace.services.project_service import ProjectService

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def static_root(tmp_path: Path) -> Path:
    root = tmp_path / "static"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<html>real-spa-marker</html>", encoding="utf-8")
    (root / "assets" / "app.a1b2c3.js").write_text("console.log('ok')", encoding="utf-8")
    (root / "assets" / "app.a1b2c3.css").write_text("body{}", encoding="utf-8")
    return root


@pytest.fixture
def initialized_project(tmp_path: Path) -> Path:
    return ProjectService().init_project(root=tmp_path, name="spa-security")


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("/../secret.py", StaticPathKind.INVALID_PATH),
        ("/%2e%2e/secret.py", StaticPathKind.INVALID_PATH),
        ("/x%2fy.js", StaticPathKind.INVALID_PATH),
        ("/x%5cy.js", StaticPathKind.INVALID_PATH),
        ("/%252e%252e%252fsecret.py", StaticPathKind.INVALID_PATH),
        ("/C:/Windows/win.ini", StaticPathKind.INVALID_PATH),
        ("//server/share/file.js", StaticPathKind.INVALID_PATH),
        ("/%00.js", StaticPathKind.INVALID_PATH),
        ("/api/v1/does-not-exist", StaticPathKind.API_PATH),
        ("/runs/123/metrics", StaticPathKind.SPA_ROUTE),
        ("/assets/missing.js", StaticPathKind.NOT_FOUND),
        ("/assets/app.a1b2c3.js", StaticPathKind.STATIC_FILE),
    ],
)
def test_static_path_classification(
    static_root: Path,
    path: str,
    kind: StaticPathKind,
) -> None:
    assert resolve_static_request(path, static_root).kind is kind


def test_symlink_escape_is_invalid(static_root: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text("secret", encoding="utf-8")
    link = static_root / "assets" / "escape.js"
    try:
        os.symlink(outside, link)
    except OSError as exc:
        pytest.skip(f"symlink creation unavailable on this platform: {exc}")
    assert (
        resolve_static_request("/assets/escape.js", static_root).kind is StaticPathKind.INVALID_PATH
    )


def test_fastapi_unknown_api_is_json_404(initialized_project: Path) -> None:
    with TestClient(create_app(initialized_project)) as client:
        response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    data = response.json()
    # FastAPI wraps HTTPException detail in {"detail": ...}
    detail = data.get("detail", data)
    error = detail.get("error", detail)
    assert error.get("code") in ("not_found", "api_not_found")


def test_fastapi_serves_spa_deep_link_and_hashed_asset(
    static_root: Path,
    initialized_project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(app_module, "STATIC_ROOT", static_root)
    with TestClient(create_app(initialized_project)) as client:
        deep_link = client.get("/runs/123/metrics")
        asset = client.get("/assets/app.a1b2c3.js")
    assert deep_link.status_code == 200
    assert "real-spa-marker" in deep_link.text
    assert asset.status_code == 200
    assert asset.text == "console.log('ok')"
    assert "javascript" in asset.headers["content-type"]


@pytest.mark.parametrize(
    "path",
    [
        "/%2e%2e/__init__.py",
        "/..%2F__init__.py",
        "/%252e%252e%252f__init__.py",
        "/%00.py",
    ],
)
def test_fastapi_attack_never_returns_index(initialized_project: Path, path: str) -> None:
    with TestClient(create_app(initialized_project)) as client:
        response = client.get(path)
    assert response.status_code in (400, 404)
    assert response.headers["content-type"].startswith("application/json")
