"""Real FastAPI E2E coverage for live and finalized RunLog-backed reads."""

from __future__ import annotations

import json
import sys
import threading
import time
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient

from researchtrace.api.app import create_app
from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService

if TYPE_CHECKING:
    from pathlib import Path


def test_live_then_final_logs_use_one_bounded_api(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="logs-api")
    release = project / "release"
    script = project / "live.py"
    script.write_text(
        "import os,pathlib,sys,time\n"
        "release = pathlib.Path(sys.argv[1])\n"
        "print('first-live-line', flush=True)\n"
        "while not release.exists(): time.sleep(0.05)\n"
        "print('second-final-line', flush=True)\n"
        + r"os.write(1, b'invalid-utf8-\xff\n')"
        + "\n"
    )
    outcome: dict[str, object] = {}

    def execute() -> None:
        try:
            outcome["run_id"] = RunService(project).execute_run(
                [sys.executable, str(script), str(release)]
            )
        except BaseException as exc:
            outcome["error"] = exc

    worker = threading.Thread(target=execute)
    worker.start()
    try:
        with TestClient(create_app(project)) as client:
            deadline = time.monotonic() + 20
            live_payload: dict[str, object] | None = None
            run_id = ""
            while time.monotonic() < deadline:
                listing = client.get("/api/v1/runs").json()
                if listing["runs"]:
                    run_id = listing["runs"][0]["id"]
                    response = client.get(
                        f"/api/v1/runs/{run_id}/logs",
                        params={"stream": "stdout", "offset": 0, "limit": 10},
                    )
                    payload = response.json()
                    if payload["writing"] and "first-live-line" in payload["lines"]:
                        live_payload = payload
                        break
                time.sleep(0.05)

            assert live_payload is not None
            assert live_payload["state"] == "writing"
            assert live_payload["source"] == "active_temp"
            assert live_payload["finalized"] is False
            assert live_payload["total_lines"] is None
            assert "active_temp_path" not in json.dumps(live_payload)

            release.touch()
            worker.join(timeout=20)
            assert worker.is_alive() is False
            assert "error" not in outcome

            first_page = client.get(
                f"/api/v1/runs/{run_id}/logs",
                params={"stream": "stdout", "offset": 0, "limit": 1},
            ).json()
            assert first_page["state"] == "finalized"
            assert first_page["source"] == "object_store"
            assert first_page["writing"] is False
            assert first_page["finalized"] is True
            assert first_page["returned"] == 1
            assert first_page["has_more"] is True
            assert first_page["next_offset"] == 1
            assert first_page["total_lines"] == 3

            second_page = client.get(
                f"/api/v1/runs/{run_id}/logs",
                params={"stream": "stdout", "offset": 1, "limit": 2},
            ).json()
            assert second_page["lines"][0] == "second-final-line"
            assert "\ufffd" in second_page["lines"][1]
            assert second_page["has_more"] is False

            tail = client.get(
                f"/api/v1/runs/{run_id}/logs",
                params={"stream": "stdout", "tail": 1},
            ).json()
            assert "\ufffd" in tail["lines"][0]

            search = client.get(
                f"/api/v1/runs/{run_id}/logs",
                params={"stream": "stdout", "search": "second-final"},
            ).json()
            assert search["lines"] == ["second-final-line"]

            legacy = client.get(f"/api/v1/runs/{run_id}/logs/stdout")
            assert legacy.status_code == 200
            assert legacy.json()["size"] <= 1_000_001
    finally:
        release.touch()
        worker.join(timeout=20)


def test_tail_truncates_oversized_single_line(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="large-line-api")
    script = project / "large_line.py"
    script.write_text("print('x' * 50000)\n")
    run_id = RunService(project).execute_run([sys.executable, str(script)])

    with TestClient(create_app(project)) as client:
        payload = client.get(
            f"/api/v1/runs/{run_id}/logs",
            params={"stream": "stdout", "tail": 1},
        ).json()

    assert len(payload["lines"][0].encode("utf-8")) == 16_384
    assert "An oversized line was truncated." in payload["warnings"]
