"""Tests for symlink security in filesystem capture."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

from researchtrace.capture.fs_collector import create_snapshot, _is_sensitive, SENSITIVE_DIR_PATTERNS


@pytest.mark.skipif(sys.platform == "win32", reason="Symlink test requires POSIX")
class TestSymlinkSecurity:
    def test_symlink_to_external_file_skipped(self, tmp_path):
        """Symlink pointing outside project root should be skipped."""
        # Create external file
        external_dir = tmp_path / "external"
        external_dir.mkdir()
        external_file = external_dir / "secret.txt"
        external_file.write_text("secret content")

        # Create project with symlink to external file
        project = tmp_path / "project"
        project.mkdir()
        link = project / "link.txt"
        link.symlink_to(external_file)

        # Also create a normal file
        (project / "normal.txt").write_text("normal content")

        # Snapshot with follow_symlinks=True
        snapshot = create_snapshot(project, follow_symlinks=True, ignore_patterns=[])

        assert "normal.txt" in snapshot.files
        assert "link.txt" not in snapshot.files

    def test_symlink_to_internal_file_included(self, tmp_path):
        """Symlink pointing inside project root should be included."""
        project = tmp_path / "project"
        project.mkdir()
        (project / "target.txt").write_text("content")
        link = project / "link.txt"
        link.symlink_to(project / "target.txt")

        snapshot = create_snapshot(project, follow_symlinks=True, ignore_patterns=[])

        assert "link.txt" in snapshot.files

    def test_no_follow_symlinks_skips_all(self, tmp_path):
        """With follow_symlinks=False, all symlinks are skipped."""
        project = tmp_path / "project"
        project.mkdir()
        (project / "target.txt").write_text("content")
        (project / "link.txt").symlink_to(project / "target.txt")

        snapshot = create_snapshot(project, follow_symlinks=False, ignore_patterns=[])

        assert "target.txt" in snapshot.files
        assert "link.txt" not in snapshot.files


class TestSensitiveDirectories:
    def test_ssh_dir_skipped(self):
        assert _is_sensitive(".ssh/id_rsa") is True
        assert _is_sensitive(".ssh/config") is True
        assert _is_sensitive(".ssh/known_hosts") is True

    def test_aws_dir_skipped(self):
        assert _is_sensitive(".aws/credentials") is True
        assert _is_sensitive(".aws/config") is True

    def test_azure_dir_skipped(self):
        assert _is_sensitive(".azure/accessTokens.json") is True

    def test_gcloud_dir_skipped(self):
        assert _is_sensitive(".config/gcloud/application_default_credentials.json") is True

    def test_kube_dir_skipped(self):
        assert _is_sensitive(".kube/config") is True

    def test_docker_dir_skipped(self):
        assert _is_sensitive(".docker/config.json") is True

    def test_normal_dir_not_skipped(self):
        assert _is_sensitive("src/main.py") is False
        assert _is_sensitive("data/results.csv") is False
        assert _is_sensitive("config/settings.toml") is False

    def test_sensitive_dir_patterns_not_empty(self):
        assert len(SENSITIVE_DIR_PATTERNS) >= 5
