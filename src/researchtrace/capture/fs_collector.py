"""Filesystem snapshot collector for detecting file changes."""
from __future__ import annotations

import fnmatch
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FileFingerprint:
    """Lightweight fingerprint of a file."""
    relative_path: str
    file_type: str  # "file", "dir", "symlink", "other"
    size: int
    mtime: float
    checksum: str | None = None  # Only computed for small changed files
    mtime_ns: int = 0
    file_identity: str | None = None
    identity_method: str | None = None
    identity_stability: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "file_type": self.file_type,
            "size": self.size,
            "mtime": self.mtime,
            "checksum": self.checksum,
            "mtime_ns": self.mtime_ns,
            "file_identity": self.file_identity,
            "identity_method": self.identity_method,
            "identity_stability": self.identity_stability,
        }


@dataclass
class FileSnapshot:
    """A snapshot of project files."""
    files: dict[str, FileFingerprint] = field(default_factory=dict)


@dataclass
class FileDiff:
    """Differences between two filesystem snapshots."""
    created: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)


DEFAULT_IGNORE_PATTERNS = [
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
]

# Files that must NEVER be read, hashed, or copied.
# These are skipped entirely during snapshot — not even stat'd.
SENSITIVE_FILE_PATTERNS = [
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    ".htpasswd",
    "credentials",
    "credentials.json",
    "service-account*.json",
    "*-credentials.json",
    "secrets.yaml",
    "secrets.yml",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "docker-compose.override.yml",
]

# Directories that must NEVER be entered during snapshot.
# These are path-prefix rules — any file under these directories is skipped.
SENSITIVE_DIR_PATTERNS = [
    ".ssh/",
    ".gnupg/",
    ".aws/",
    ".azure/",
    ".config/gcloud/",
    ".kube/",
    ".docker/",
    ".git-credentials",
    ".netrc",
]


def _is_sensitive(relative_path: str) -> bool:
    """Check if a file matches a sensitive pattern that must never be read."""
    name = Path(relative_path).name
    # Check basename patterns
    for pattern in SENSITIVE_FILE_PATTERNS:
        if fnmatch.fnmatch(name, pattern):
            return True
        if fnmatch.fnmatch(relative_path, pattern):
            return True
    # Check directory component patterns — any path component matching a sensitive dir name
    sensitive_dir_names = {d.rstrip("/") for d in SENSITIVE_DIR_PATTERNS}
    # Also include nested patterns like .config/gcloud
    sensitive_nested = [d.rstrip("/") for d in SENSITIVE_DIR_PATTERNS if "/" in d.rstrip("/")]

    parts = relative_path.split("/")
    for i, part in enumerate(parts):
        # Check if this component is a sensitive directory name
        if part in sensitive_dir_names:
            return True
        # Check nested patterns (e.g., .config/gcloud)
        for nested in sensitive_nested:
            nested_parts = nested.split("/")
            if (
                i + len(nested_parts) <= len(parts)
                and parts[i : i + len(nested_parts)] == nested_parts
            ):
                return True
    return False


def _should_ignore(relative_path: str, patterns: list[str]) -> bool:
    """Check if a path should be ignored based on glob patterns."""
    for pattern in patterns:
        # Direct match
        if fnmatch.fnmatch(relative_path, pattern):
            return True
        # Match against any path segment
        # For patterns like ".venv/**", check if any ancestor or component is ".venv"
        clean_pattern = pattern.rstrip("*").rstrip("/")
        parts = relative_path.split("/")
        for i in range(len(parts)):
            partial = "/".join(parts[:i + 1])
            if fnmatch.fnmatch(partial, clean_pattern):
                return True
            if fnmatch.fnmatch(partial + "/", clean_pattern + "/"):
                return True
            # Also check if any individual path component matches the pattern root
            if fnmatch.fnmatch(parts[i], clean_pattern):
                return True
    return False


def _compute_checksum(path: Path, max_bytes: int = 1024 * 1024) -> str | None:
    """Compute SHA-256 checksum for a file, skipping very large files."""
    try:
        size = path.stat().st_size
        if size > max_bytes:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()
    except (OSError, PermissionError):
        return None


def parse_gitignore(gitignore_path: Path) -> list[str]:
    """Parse a .gitignore file and return glob patterns."""
    patterns = []
    try:
        with open(gitignore_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                # Convert gitignore pattern to glob pattern
                if line.startswith("!"):
                    continue  # Negation not supported yet
                # Ensure directory patterns match at any depth
                if line.endswith("/"):
                    patterns.append(line + "**")
                else:
                    patterns.append(line)
    except (OSError, PermissionError):
        pass
    return patterns


def create_snapshot(
    project_root: Path,
    ignore_patterns: list[str] | None = None,
    follow_symlinks: bool = False,
    hash_max_bytes: int = 104_857_600,
    scanner_index: Any = None,
) -> FileSnapshot:
    """Create a filesystem snapshot of the project using top-down traversal.

    If scanner_index is provided, uses it to skip hashing for unchanged files
    (same size and mtime_ns).
    """
    patterns = list(DEFAULT_IGNORE_PATTERNS)
    if ignore_patterns:
        patterns.extend(pattern for pattern in ignore_patterns if pattern not in patterns)

    # Add .gitignore patterns
    gitignore = project_root / ".gitignore"
    if gitignore.exists():
        patterns = patterns + parse_gitignore(gitignore)

    # Add .researchtraceignore patterns
    rtignore = project_root / ".researchtraceignore"
    if rtignore.exists():
        patterns = patterns + parse_gitignore(rtignore)

    snapshot = FileSnapshot()
    resolved_root = project_root.resolve()
    visited_inodes: set[tuple[int, int]] = set()  # (st_dev, st_ino)

    for dirpath, dirnames, filenames in os.walk(str(project_root), topdown=True, followlinks=follow_symlinks):
        current_dir = Path(dirpath)

        # Cycle detection: check if we've already visited this directory
        try:
            stat = current_dir.stat()
            inode_key = (stat.st_dev, stat.st_ino)
            if inode_key in visited_inodes:
                dirnames.clear()  # Don't descend further
                continue
            visited_inodes.add(inode_key)
        except OSError:
            pass

        # Get relative path of current directory
        try:
            rel_dir = current_dir.relative_to(project_root).as_posix()
        except ValueError:
            dirnames.clear()
            continue

        # Prune ignored and sensitive directories IN-PLACE
        # This prevents os.walk from entering them at all
        pruned_dirs = []
        for d in list(dirnames):
            rel_path = f"{rel_dir}/{d}" if rel_dir != "." else d

            # Check ignore patterns
            if _should_ignore(rel_path + "/", patterns):
                pruned_dirs.append(d)
                continue

            # Check sensitive directories
            if _is_sensitive(rel_path + "/"):
                pruned_dirs.append(d)
                continue

            # Check symlink directories (don't follow symlinks to dirs unless allowed)
            dir_full = current_dir / d
            if dir_full.is_symlink() and not follow_symlinks:
                pruned_dirs.append(d)
                continue

            # Even with follow_symlinks, verify symlink target is within project
            if dir_full.is_symlink() and follow_symlinks:
                try:
                    resolved = dir_full.resolve(strict=True)
                    resolved.relative_to(resolved_root)
                except (ValueError, OSError):
                    pruned_dirs.append(d)
                    continue

        # Remove pruned directories from dirnames so os.walk won't enter them
        for d in pruned_dirs:
            if d in dirnames:
                dirnames.remove(d)

        # Process files
        for filename in filenames:
            rel_path = f"{rel_dir}/{filename}" if rel_dir != "." else filename
            file_full = current_dir / filename

            # Skip ignored
            if _should_ignore(rel_path, patterns):
                continue

            # Skip sensitive
            if _is_sensitive(rel_path):
                continue

            try:
                if file_full.is_symlink():
                    if not follow_symlinks:
                        continue
                    # Verify symlink target within project root
                    try:
                        resolved = file_full.resolve(strict=True)
                        resolved.relative_to(resolved_root)
                    except (ValueError, OSError):
                        continue
                    stat = file_full.stat(follow_symlinks=True)
                    file_type = "symlink"
                elif file_full.is_file():
                    stat = file_full.stat()
                    file_type = "file"
                else:
                    continue

                fingerprint = FileFingerprint(
                    relative_path=rel_path,
                    file_type=file_type,
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    mtime_ns=stat.st_mtime_ns,
                )
                # Content is verified even if size/mtime are unchanged. This is
                # required because callers can restore mtimes after rewriting.
                if file_type in ("file", "symlink") and stat.st_size <= hash_max_bytes:
                    fingerprint.checksum = _compute_checksum(file_full, max_bytes=hash_max_bytes)
                from researchtrace.capture.scanner_index import stable_file_identity

                (
                    fingerprint.file_identity,
                    fingerprint.identity_method,
                    fingerprint.identity_stability,
                ) = stable_file_identity(
                    relative_path=rel_path,
                    stat_result=stat,
                    fingerprint=fingerprint.checksum,
                )
                if (
                    scanner_index is not None
                    and fingerprint.identity_method == "path_metadata_fingerprint"
                ):
                    scanner_index.add_warning(
                        f"Stable file identity unavailable for {rel_path}; fallback used."
                    )
                snapshot.files[rel_path] = fingerprint
            except (OSError, PermissionError):
                continue

    return snapshot


def diff_snapshots(
    before: FileSnapshot,
    after: FileSnapshot,
    project_root: Path,
    hash_max_bytes: int = 104_857_600,
) -> FileDiff:
    """Compare two filesystem snapshots and compute changed files."""
    diff = FileDiff()

    before_paths = set(before.files.keys())
    after_paths = set(after.files.keys())

    # Created files
    diff.created = sorted(after_paths - before_paths)

    # Deleted files
    diff.deleted = sorted(before_paths - after_paths)

    # Modified files: check common paths for size/mtime changes
    common = before_paths & after_paths
    for path in sorted(common):
        b = before.files[path]
        a = after.files[path]
        if (
            b.size != a.size
            or b.mtime_ns != a.mtime_ns
            or b.file_identity != a.file_identity
        ):
            diff.modified.append(path)
        elif b.checksum and a.checksum and b.checksum != a.checksum:
            diff.modified.append(path)  # Content changed but size/mtime same

    return diff


def classify_artifact(relative_path: str) -> str:
    """Classify a file as an artifact kind."""
    from researchtrace.domain.enums import ArtifactKind

    ext = Path(relative_path).suffix.lower()
    name = Path(relative_path).name.lower()

    image_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff", ".svg"}
    table_exts = {".csv", ".tsv", ".parquet", ".feather", ".hdf5", ".h5"}
    json_exts = {".json", ".jsonl"}
    model_exts = {".pt", ".pth", ".onnx", ".pb", ".h5", ".pkl", ".pickle", ".joblib", ".safetensors"}
    log_exts = {".log", ".txt"}
    report_exts = {".html", ".pdf", ".md"}

    if ext in image_exts:
        return ArtifactKind.IMAGE.value
    if ext in table_exts:
        return ArtifactKind.TABLE.value
    if ext in json_exts:
        return ArtifactKind.JSON.value
    if ext in model_exts:
        return ArtifactKind.MODEL.value
    if ext in log_exts:
        return ArtifactKind.LOG.value
    if ext in report_exts:
        return ArtifactKind.REPORT.value
    if name.endswith(".patch") or ext == ".diff":
        return ArtifactKind.PATCH.value

    return ArtifactKind.OTHER.value
