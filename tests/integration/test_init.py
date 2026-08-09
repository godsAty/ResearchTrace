"""Integration tests for project initialization."""
import subprocess
import sys
from pathlib import Path

import pytest


class TestInitCommand:
    """Test rtrace init creates valid project structure."""

    def test_init_creates_structure(self, tmp_path):
        """Initializing creates .researchtrace.toml and .researchtrace/ directory."""
        # We test the service directly since CLI requires the full app
        from researchtrace.services.project_service import ProjectService

        svc = ProjectService()
        result = svc.init_project(root=tmp_path, name="test-project")

        assert (result / ".researchtrace.toml").exists()
        assert (result / ".researchtrace").is_dir()
        assert (result / ".researchtrace" / "objects").is_dir()
        assert (result / ".researchtrace" / "runs").is_dir()
        assert (result / ".researchtrace" / "reports").is_dir()
        assert (result / ".researchtrace" / "researchtrace.db").exists()

    def test_init_updates_gitignore(self, tmp_path):
        """Init adds .researchtrace/ to .gitignore."""
        from researchtrace.services.project_service import ProjectService

        gitignore = tmp_path / ".gitignore"
        gitignore.write_text("*.pyc\n__pycache__/\n", encoding="utf-8")

        svc = ProjectService()
        svc.init_project(root=tmp_path)

        content = gitignore.read_text(encoding="utf-8")
        assert ".researchtrace/" in content
        assert "*.pyc" in content  # Preserves existing content

    def test_init_creates_gitignore(self, tmp_path):
        """Init creates .gitignore if it doesn't exist."""
        from researchtrace.services.project_service import ProjectService

        svc = ProjectService()
        svc.init_project(root=tmp_path)

        gitignore = tmp_path / ".gitignore"
        assert gitignore.exists()
        assert ".researchtrace/" in gitignore.read_text(encoding="utf-8")

    def test_init_is_idempotent(self, tmp_path):
        """Running init twice doesn't fail or corrupt."""
        from researchtrace.services.project_service import ProjectService

        svc = ProjectService()
        svc.init_project(root=tmp_path, name="project-1")
        # Second init should not fail
        svc.init_project(root=tmp_path, name="project-2")

        assert (tmp_path / ".researchtrace.toml").exists()

    def test_init_config_is_valid(self, tmp_path):
        """Created config can be loaded."""
        from researchtrace.services.project_service import ProjectService
        from researchtrace.config.settings import load_config

        svc = ProjectService()
        svc.init_project(root=tmp_path, name="my-project")

        config = load_config(tmp_path)
        assert config.name == "my-project"
