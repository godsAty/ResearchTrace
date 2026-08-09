"""Integration tests for run export."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

from researchtrace.services.project_service import ProjectService
from researchtrace.services.export_service import export_run


class TestExport:
    """Test run export functionality."""

    @pytest.fixture
    def project_with_run(self, tmp_path):
        svc = ProjectService()
        project = svc.init_project(root=tmp_path, name="export-test")

        script = project / "test.py"
        script.write_text("print('export test')\n")

        from researchtrace.services.run_service import RunService
        run_svc = RunService(project)
        run_id = run_svc.execute_run(command=[sys.executable, str(script)])
        return project, run_id

    def test_export_creates_zip(self, project_with_run, tmp_path):
        project, run_id = project_with_run
        db_path = project / ".researchtrace" / "researchtrace.db"
        output = tmp_path / "bundle.zip"

        export_run(project, db_path, run_id[:8], output)
        assert output.exists()
        assert zipfile.is_zipfile(str(output))

    def test_export_contains_manifest(self, project_with_run, tmp_path):
        project, run_id = project_with_run
        db_path = project / ".researchtrace" / "researchtrace.db"
        output = tmp_path / "bundle.zip"

        export_run(project, db_path, run_id[:8], output)

        with zipfile.ZipFile(str(output), "r") as zf:
            names = zf.namelist()
            assert "export-manifest.json" in names
            assert "checksums.json" in names

            manifest = json.loads(zf.read("export-manifest.json"))
            assert manifest["schema_version"] == 3
            assert manifest["export_format"] == "researchtrace-run-bundle"
            assert "runs" in manifest
