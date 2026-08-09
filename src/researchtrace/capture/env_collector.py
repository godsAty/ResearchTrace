"""Environment capture for experiment runs."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import struct
import sys
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class EnvironmentInfo:
    """Captured environment state."""
    python_version: Optional[str] = None
    python_executable: Optional[str] = None
    platform: Optional[str] = None
    architecture: Optional[str] = None
    hostname_hash: Optional[str] = None
    installed_packages: list[dict[str, str]] = field(default_factory=list)
    safe_env_metadata: dict[str, Any] = field(default_factory=dict)
    hardware: dict[str, Any] = field(default_factory=dict)
    gpu: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


# Safe environment variables that can be recorded (non-secret)
SAFE_ENV_VARS = {
    "HOME", "USER", "SHELL", "LANG", "LC_ALL", "TERM",
    "DISPLAY", "XDG_SESSION_TYPE", "XDG_DATA_DIRS",
    "PATH", "PYTHONPATH", "PYTHONIOENCODING",
    "CONDA_DEFAULT_ENV", "CONDA_PREFIX", "VIRTUAL_ENV",
    "CI", "GITHUB_ACTIONS", "GITHUB_RUN_ID",
    "RTRACE_*",
}


def _is_safe_env_var(name: str) -> bool:
    """Check if an environment variable is safe to record."""
    name_upper = name.upper()
    for pattern in SAFE_ENV_VARS:
        if pattern.endswith("*"):
            if name_upper.startswith(pattern[:-1]):
                return True
        elif name_upper == pattern:
            return True
    return False


def _hash_hostname(hostname: str) -> str:
    """Hash hostname for privacy."""
    return hashlib.sha256(hostname.encode()).hexdigest()[:16]


def _get_gpu_info() -> dict[str, Any]:
    """Best-effort GPU information collection."""
    gpu_info: dict[str, Any] = {"available": False}

    # Try nvidia-smi
    try:
        import subprocess
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            gpus = []
            for line in result.stdout.strip().split("\n"):
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3:
                    gpus.append({
                        "name": parts[0],
                        "memory": parts[1],
                        "driver_version": parts[2],
                    })
            if gpus:
                gpu_info = {"available": True, "gpus": gpus}
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    return gpu_info


def _get_installed_packages() -> tuple[list[dict[str, str]], list[str]]:
    """Get installed Python packages using importlib.metadata."""
    packages = []
    warnings: list[str] = []
    try:
        from importlib.metadata import distributions
        for dist in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
            packages.append({
                "name": dist.metadata["Name"],
                "version": dist.metadata["Version"],
            })
    except Exception as e:
        warnings.append(f"Failed to enumerate installed packages: {e}")
    return packages, warnings


def collect_environment_info() -> EnvironmentInfo:
    """Collect current environment information."""
    info = EnvironmentInfo()

    info.python_version = sys.version
    info.python_executable = sys.executable
    info.platform = platform.platform()
    info.architecture = platform.machine()

    # Hash hostname for privacy
    try:
        hostname = platform.node()
        info.hostname_hash = _hash_hostname(hostname)
    except Exception as e:
        info.warnings.append(f"Failed to hash hostname: {e}")

    # Installed packages
    info.installed_packages, pkg_warnings = _get_installed_packages()
    info.warnings.extend(pkg_warnings)

    # Hardware info
    info.hardware = {
        "cpu_count": os.cpu_count(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }

    # Try to get memory info
    try:
        import psutil
        mem = psutil.virtual_memory()
        info.hardware["total_memory_bytes"] = mem.total
    except ImportError:
        pass  # psutil not installed; not a warning condition
    except Exception as e:
        info.warnings.append(f"Failed to collect memory info: {e}")

    # GPU info
    try:
        info.gpu = _get_gpu_info()
    except Exception:
        info.warnings.append("Failed to collect GPU information")

    # Safe environment metadata
    for key, value in os.environ.items():
        if _is_safe_env_var(key):
            info.safe_env_metadata[key] = value

    return info
