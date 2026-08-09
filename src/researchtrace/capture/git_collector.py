"""Git state capture for experiment runs."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class GitInfo:
    """Captured Git state."""
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    commit_subject: Optional[str] = None
    repository_dirty: Optional[bool] = None
    tracked_diff: Optional[str] = None
    untracked_files: list[str] = field(default_factory=list)
    remote_url_redacted: Optional[str] = None
    warnings: list[str] = field(default_factory=list)


def _run_git(args: list[str], cwd: Path) -> tuple[str, bool]:
    """Run a git command and return (stdout, success)."""
    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.stdout.strip(), result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return "", False


def _redact_url(url: str) -> str:
    """Redact credentials from Git remote URLs."""
    import re
    # Redact token/password in URLs like https://token@github.com/...
    url = re.sub(r"https?://[^@]+@", "https://[REDACTED]@", url)
    # Redact ssh://user@... style
    url = re.sub(r"ssh://[^@]+@", "ssh://[REDACTED]@", url)
    # Redact git@ style (keep structure)
    url = re.sub(r"git@([^:]+):(.+)", r"git@\1:\2", url)
    return url


def collect_git_info(project_root: Path) -> GitInfo:
    """Collect Git state from the project root."""
    info = GitInfo()

    # Check if git is available
    _, git_ok = _run_git(["--version"], project_root)
    if not git_ok:
        info.warnings.append("Git is not installed or not available")
        return info

    # Check if this is a git repo
    _, is_repo = _run_git(["rev-parse", "--is-inside-work-tree"], project_root)
    if not is_repo:
        info.warnings.append("Not a Git repository")
        return info

    # Get branch
    branch, ok = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], project_root)
    if ok:
        info.branch = branch

    # Get commit SHA
    sha, ok = _run_git(["rev-parse", "HEAD"], project_root)
    if ok:
        info.commit_sha = sha

    # Get commit subject
    subject, ok = _run_git(["log", "-1", "--format=%s"], project_root)
    if ok:
        info.commit_subject = subject

    # Check dirty state
    status, ok = _run_git(["status", "--porcelain"], project_root)
    if ok:
        info.repository_dirty = bool(status.strip())

    # Get staged + unstaged diff
    diff, ok = _run_git(["diff", "HEAD"], project_root)
    if ok and diff:
        info.tracked_diff = diff

    # Get untracked file names (not contents)
    untracked, ok = _run_git(["ls-files", "--others", "--exclude-standard"], project_root)
    if ok and untracked:
        info.untracked_files = [f for f in untracked.split("\n") if f.strip()]

    # Get and redact remote URL
    remote, ok = _run_git(["remote", "get-url", "origin"], project_root)
    if ok and remote:
        info.remote_url_redacted = _redact_url(remote)

    return info
