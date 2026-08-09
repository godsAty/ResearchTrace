"""Tests for configuration loading and management."""
import os
import tempfile
from pathlib import Path

import pytest

from researchtrace.config.settings import (
    IgnoreConfig,
    CaptureConfig,
    MetricsConfig,
    ProjectConfig,
    WebConfig,
    PrivacyConfig,
    load_config,
    find_project_root,
    find_git_root,
    _apply_env_overrides,
)


class TestProjectConfig:
    def test_default_config(self):
        config = ProjectConfig()
        assert config.name == "unnamed-project"
        assert config.capture.follow_symlinks is False
        assert config.capture.resource_monitor is True
        assert config.capture.redact_logs is True
        assert config.capture.artifact_max_bytes == 26_214_400
        assert config.web.host == "127.0.0.1"
        assert config.web.port == 0
        assert config.web.language == "en"
        assert config.privacy.record_environment_values is False

    def test_ignore_patterns_default(self):
        config = CaptureConfig()
        assert ".git/**" in config.ignore.patterns
        assert ".researchtrace/**" in config.ignore.patterns
        assert ".venv/**" in config.ignore.patterns
        assert "__pycache__/**" in config.ignore.patterns

    def test_metrics_config_defaults(self):
        config = MetricsConfig()
        assert config.generic_log_extraction is True
        assert config.json_inspection_max_bytes == 5_242_880
        assert config.csv_inspection_max_bytes == 10_485_760

    def test_privacy_config_defaults(self):
        config = PrivacyConfig()
        assert config.record_environment_values is False

    def test_capture_hash_max_bytes(self):
        config = CaptureConfig()
        assert config.hash_max_bytes == 104_857_600

    def test_all_ignore_patterns_present(self):
        config = IgnoreConfig()
        expected = [
            ".git/**", ".researchtrace/**", ".venv/**", "venv/**",
            "env/**", "node_modules/**", "__pycache__/**", ".pytest_cache/**",
            ".mypy_cache/**", ".ruff_cache/**", ".ipynb_checkpoints/**",
            "dist/**", "build/**",
        ]
        for pat in expected:
            assert pat in config.patterns


class TestLoadConfig:
    def test_load_from_toml(self, tmp_path):
        config_path = tmp_path / ".researchtrace.toml"
        config_path.write_text(
            'name = "test-project"\n\n[capture]\nfollow_symlinks = true\nartifact_max_bytes = 1024\n',
            encoding="utf-8",
        )
        config = load_config(tmp_path)
        assert config.name == "test-project"
        assert config.capture.follow_symlinks is True
        assert config.capture.artifact_max_bytes == 1024

    def test_load_missing_config_returns_defaults(self, tmp_path):
        config = load_config(tmp_path)
        assert config.name == "unnamed-project"
        assert config.capture.follow_symlinks is False

    def test_load_partial_toml(self, tmp_path):
        config_path = tmp_path / ".researchtrace.toml"
        config_path.write_text('name = "partial"\n', encoding="utf-8")
        config = load_config(tmp_path)
        assert config.name == "partial"
        # Defaults preserved for unspecified fields
        assert config.web.host == "127.0.0.1"
        assert config.web.port == 0

    def test_load_web_section(self, tmp_path):
        config_path = tmp_path / ".researchtrace.toml"
        config_path.write_text(
            'name = "web-test"\n\n[web]\nhost = "0.0.0.0"\nport = 8080\nlanguage = "zh"\n',
            encoding="utf-8",
        )
        config = load_config(tmp_path)
        assert config.web.host == "0.0.0.0"
        assert config.web.port == 8080
        assert config.web.language == "zh"


class TestFindProjectRoot:
    def test_find_with_toml(self, tmp_path):
        (tmp_path / ".researchtrace.toml").write_text('name = "test"\n', encoding="utf-8")
        (tmp_path / ".researchtrace").mkdir()
        result = find_project_root(tmp_path)
        assert result == tmp_path

    def test_find_with_git(self, tmp_path):
        """git + toml without .researchtrace/ dir is NOT enough."""
        (tmp_path / ".git").mkdir()
        (tmp_path / ".researchtrace.toml").write_text('name = "test"\n', encoding="utf-8")
        result = find_project_root(tmp_path)
        assert result is None

    def test_find_nested(self, tmp_path):
        nested = tmp_path / "a" / "b"
        nested.mkdir(parents=True)
        (tmp_path / ".researchtrace.toml").write_text('name = "test"\n', encoding="utf-8")
        (tmp_path / ".researchtrace").mkdir()
        result = find_project_root(nested)
        assert result == tmp_path

    def test_no_project_found(self, tmp_path):
        nested = tmp_path / "empty"
        nested.mkdir()
        result = find_project_root(nested)
        assert result is None

    def test_git_only_not_project(self, tmp_path):
        """A .git directory alone does NOT make a project root."""
        (tmp_path / ".git").mkdir()
        result = find_project_root(tmp_path)
        assert result is None

    def test_toml_only_not_project(self, tmp_path):
        """.researchtrace.toml alone without .researchtrace/ dir is NOT a root."""
        (tmp_path / ".researchtrace.toml").write_text('name = "test"\n', encoding="utf-8")
        result = find_project_root(tmp_path)
        assert result is None

    def test_find_git_root(self, tmp_path):
        """find_git_root finds real Git repository."""
        import subprocess
        subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True, check=True)
        from researchtrace.config.settings import find_git_root
        result = find_git_root(tmp_path)
        assert result == tmp_path


class TestEnvOverrides:
    def test_override_web_port(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_WEB_PORT", "9999")
        config = _apply_env_overrides(config)
        assert config.web.port == 9999

    def test_override_capture_redact(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_CAPTURE_REDACT_LOGS", "false")
        config = _apply_env_overrides(config)
        assert config.capture.redact_logs is False

    def test_override_bool_true(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_CAPTURE_FOLLOW_SYMLINKS", "true")
        config = _apply_env_overrides(config)
        assert config.capture.follow_symlinks is True

    def test_override_bool_yes(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_CAPTURE_RESOURCE_MONITOR", "yes")
        config = _apply_env_overrides(config)
        assert config.capture.resource_monitor is True

    def test_override_string(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_WEB_HOST", "0.0.0.0")
        config = _apply_env_overrides(config)
        assert config.web.host == "0.0.0.0"

    def test_override_int(self, monkeypatch):
        config = ProjectConfig()
        monkeypatch.setenv("RTRACE_CAPTURE_ARTIFACT_MAX_BYTES", "512")
        config = _apply_env_overrides(config)
        assert config.capture.artifact_max_bytes == 512

    def test_no_overrides(self):
        config = ProjectConfig()
        original_port = config.web.port
        config = _apply_env_overrides(config)
        assert config.web.port == original_port
