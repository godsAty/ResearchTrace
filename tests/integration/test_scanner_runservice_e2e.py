"""Real ProcessRunner-to-RunService scanner identity and content detection."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

from researchtrace.domain.models import FileChange
from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session

if TYPE_CHECKING:
    from pathlib import Path


def test_real_run_detects_content_change_with_restored_metadata(tmp_path: Path) -> None:
    project = ProjectService().init_project(root=tmp_path, name="scanner-runservice")
    payload = project / "payload.txt"
    payload.write_text("1111")
    script = project / "rewrite.py"
    script.write_text(
        "import os,pathlib,sys\n"
        "path = pathlib.Path(sys.argv[1])\n"
        "stat = path.stat()\n"
        "path.write_text('2222')\n"
        "os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))\n"
    )

    run_id = RunService(project).execute_run(
        [sys.executable, str(script), str(payload)]
    )

    with ProjectDatabase(
        project / ".researchtrace" / "researchtrace.db"
    ) as db, get_session(db.session_factory) as session:
        change = (
            session.query(FileChange)
            .filter(
                FileChange.run_id == run_id,
                FileChange.relative_path == "payload.txt",
            )
            .one()
        )
        assert change.change_type == "modified"

    index = json.loads(
        (project / ".researchtrace" / "scanner-index.json").read_text()
    )
    entry = next(
        item for item in index["entries"] if item["relative_path"] == "payload.txt"
    )
    assert entry["fingerprint"] is not None
    assert entry["identity_method"] in {"windows_file_id", "posix_dev_ino"}
    assert entry["identity_stability"] == "high"
