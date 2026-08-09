"""Typed configuration for ResearchTrace."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class IgnoreConfig(BaseModel):
    """File ignore patterns."""
    patterns: list[str] = Field(default_factory=lambda: [
        ".git/**",
        ".researchtrace/**",
        ".venv/**",
        "venv/**",
        "env/**",
        "node_modules/**",
        "__pycache__/**",
        ".pytest_cache/**",
        ".mypy_cache/**",
        ".ruff_cache/**",
        ".ipynb_checkpoints/**",
        "dist/**",
        "build/**",
    ])


class CaptureConfig(BaseModel):
    """Capture engine configuration."""
    follow_symlinks: bool = False
    resource_monitor: bool = True
    redact_logs: bool = True
    artifact_max_bytes: int = 26_214_400  # 25 MB
    hash_max_bytes: int = 104_857_600  # 100 MB
    ignore: IgnoreConfig = Field(default_factory=IgnoreConfig)


class MetricsConfig(BaseModel):
    """Metric extraction configuration."""
    generic_log_extraction: bool = True
    json_inspection_max_bytes: int = 5_242_880  # 5 MB
    csv_inspection_max_bytes: int = 10_485_760  # 10 MB


class WebConfig(BaseModel):
    """Web server configuration."""
    host: str = "127.0.0.1"
    port: int = 0
    language: str = "en"


class PrivacyConfig(BaseModel):
    """Privacy settings."""
    record_environment_values: bool = False


class ProjectConfig(BaseModel):
    """Top-level project configuration."""
    name: str = "unnamed-project"
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)


def _apply_env_overrides(config: ProjectConfig) -> ProjectConfig:
    """Apply RTRACE_ prefixed environment variable overrides."""
    env_map = {
        "RTRACE_CAPTURE_FOLLOW_SYMLINKS": ("capture", "follow_symlinks", bool),
        "RTRACE_CAPTURE_RESOURCE_MONITOR": ("capture", "resource_monitor", bool),
        "RTRACE_CAPTURE_REDACT_LOGS": ("capture", "redact_logs", bool),
        "RTRACE_CAPTURE_ARTIFACT_MAX_BYTES": ("capture", "artifact_max_bytes", int),
        "RTRACE_WEB_HOST": ("web", "host", str),
        "RTRACE_WEB_PORT": ("web", "port", int),
        "RTRACE_WEB_LANGUAGE": ("web", "language", str),
        "RTRACE_PRIVACY_RECORD_ENV_VALUES": ("privacy", "record_environment_values", bool),
    }
    for env_key, (section, field, type_) in env_map.items():
        val = os.environ.get(env_key)
        if val is not None:
            section_obj = getattr(config, section)
            if type_ is bool:
                parsed = val.lower() in ("1", "true", "yes")
            elif type_ is int:
                parsed = int(val)
            else:
                parsed = val
            setattr(section_obj, field, parsed)
    return config


def load_config(project_root: Path) -> ProjectConfig:
    """Load configuration from .researchtrace.toml in the project root."""
    config_path = project_root / ".researchtrace.toml"
    if config_path.exists():
        # Use tomllib (3.11+) or tomli
        try:
            import tomllib
        except ModuleNotFoundError:
            import tomli as tomllib  # type: ignore[no-redef]

        with open(config_path, "rb") as f:
            data = tomllib.load(f)
        config = ProjectConfig(**data)
    else:
        config = ProjectConfig()
    return _apply_env_overrides(config)


def find_project_root(start: Optional[Path] = None) -> Optional[Path]:
    """Find a ResearchTrace project root (requires .researchtrace.toml)."""
    current = start or Path.cwd()
    current = current.resolve()
    for parent in [current, *current.parents]:
        if (parent / ".researchtrace.toml").exists() and (parent / ".researchtrace").is_dir():
            return parent
    return None


def find_git_root(start: Optional[Path] = None) -> Optional[Path]:
    """Find the nearest Git repository root."""
    import subprocess
    current = start or Path.cwd()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(current),
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip()).resolve()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass
    return None


def get_project_root_or_error(start: Optional[Path] = None) -> Path:
    """Get project root or raise an error."""
    root = find_project_root(start)
    if root is None:
        raise RuntimeError(
            "No ResearchTrace project found. Run 'rtrace init' to initialize one."
        )
    return root
