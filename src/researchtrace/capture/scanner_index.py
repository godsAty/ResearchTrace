"""Persistent scanner identity and content-fingerprint index."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path


@dataclass
class FileIndexEntry:
    """A persisted file identity and content observation."""

    relative_path: str
    size: int
    mtime_ns: int
    file_identity: str
    fingerprint: str | None = None
    last_seen: float = 0.0
    ignore_source: str | None = None
    identity_method: str = "path_metadata_fingerprint"
    identity_stability: str = "low"

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "size": self.size,
            "mtime_ns": self.mtime_ns,
            "file_identity": self.file_identity,
            "fingerprint": self.fingerprint,
            "last_seen": self.last_seen,
            "ignore_source": self.ignore_source,
            "identity_method": self.identity_method,
            "identity_stability": self.identity_stability,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FileIndexEntry:
        known = {
            "relative_path",
            "size",
            "mtime_ns",
            "file_identity",
            "fingerprint",
            "last_seen",
            "ignore_source",
            "identity_method",
            "identity_stability",
        }
        return cls(**{key: value for key, value in data.items() if key in known})


@dataclass
class IndexChange:
    """A change detected by the persistent index."""

    relative_path: str
    change_type: str
    old_entry: FileIndexEntry | None = None
    new_entry: FileIndexEntry | None = None


class ScannerIndex:
    """Project-bound persistent index with explicit identity policy."""

    SCHEMA_VERSION = 2

    def __init__(self, index_path: Path, project_root: Path) -> None:
        self.index_path = index_path
        self.project_root = project_root.resolve()
        self.project_identifier = hashlib.sha256(
            os.path.normcase(str(self.project_root)).encode("utf-8")
        ).hexdigest()
        self.identity_policy = {
            "preferred": "windows_file_id" if os.name == "nt" else "posix_dev_ino",
            "fallback": "path_metadata_fingerprint",
            "content_verification": "sha256_within_hash_limit",
        }
        self.warnings: list[str] = []
        self._entries: dict[str, FileIndexEntry] = {}
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        if not self.index_path.exists():
            return
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "entries" not in data:
                self.warnings.append("Scanner index format is invalid; rebuilding.")
                return
            if data.get("schema_version") not in (1, self.SCHEMA_VERSION):
                self.warnings.append("Scanner index schema mismatch; rebuilding.")
                return
            stored_identifier = data.get("project_identifier")
            if stored_identifier and stored_identifier != self.project_identifier:
                self.warnings.append("Scanner index project identifier mismatch; rebuilding.")
                return
            stored_root = data.get("project_root")
            if stored_root and stored_root != str(self.project_root):
                self.warnings.append("Scanner index project root mismatch; rebuilding.")
                return
            for entry_data in data["entries"]:
                entry = FileIndexEntry.from_dict(entry_data)
                self._entries[entry.relative_path] = entry
        except (json.JSONDecodeError, OSError, TypeError, ValueError):
            self.warnings.append("Scanner index could not be read; rebuilding.")
            self._entries = {}

    def save(self) -> None:
        """Flush, fsync, and atomically replace the persistent index."""
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.index_path.with_name(f"{self.index_path.name}.{os.getpid()}.tmp")
        output = {
            "schema_version": self.SCHEMA_VERSION,
            "project_root": str(self.project_root),
            "project_identifier": self.project_identifier,
            "identity_policy": self.identity_policy,
            "warnings": self.warnings,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "entries": [entry.to_dict() for entry in self._entries.values()],
        }
        try:
            with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(output, handle, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.index_path)
            if os.name != "nt":
                directory_fd = os.open(self.index_path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        except OSError:
            tmp_path.unlink(missing_ok=True)
            raise

    def update_entry(
        self,
        relative_path: str,
        size: int,
        mtime_ns: int,
        file_identity: str,
        fingerprint: str | None = None,
        identity_method: str = "path_metadata_fingerprint",
        identity_stability: str = "low",
    ) -> None:
        with self._lock:
            self._entries[relative_path] = FileIndexEntry(
                relative_path=relative_path,
                size=size,
                mtime_ns=mtime_ns,
                file_identity=file_identity,
                fingerprint=fingerprint,
                last_seen=time.time(),
                identity_method=identity_method,
                identity_stability=identity_stability,
            )

    def get_entry(self, relative_path: str) -> FileIndexEntry | None:
        return self._entries.get(relative_path)

    def remove_entry(self, relative_path: str) -> bool:
        with self._lock:
            if relative_path not in self._entries:
                return False
            del self._entries[relative_path]
            return True

    def detect_changes(
        self,
        current_files: dict[str, tuple[int, int, str] | tuple[int, int, str, str | None]],
    ) -> list[IndexChange]:
        changes: list[IndexChange] = []
        current_paths = set(current_files)
        indexed_paths = set(self._entries)

        for path in sorted(current_paths - indexed_paths):
            values = current_files[path]
            size, mtime_ns, identity = values[:3]
            fingerprint = values[3] if len(values) > 3 else None
            changes.append(
                IndexChange(
                    relative_path=path,
                    change_type="created",
                    new_entry=FileIndexEntry(
                        path,
                        size,
                        mtime_ns,
                        identity,
                        fingerprint=fingerprint,
                    ),
                )
            )

        for path in sorted(indexed_paths - current_paths):
            changes.append(
                IndexChange(path, "deleted", old_entry=self._entries[path])
            )

        for path in sorted(current_paths & indexed_paths):
            old = self._entries[path]
            values = current_files[path]
            size, mtime_ns, identity = values[:3]
            fingerprint = values[3] if len(values) > 3 else None
            modified = (
                old.size != size
                or old.mtime_ns != mtime_ns
                or old.file_identity != identity
                or (
                    old.fingerprint is not None
                    and fingerprint is not None
                    and old.fingerprint != fingerprint
                )
            )
            if modified:
                changes.append(
                    IndexChange(
                        path,
                        "modified",
                        old_entry=old,
                        new_entry=FileIndexEntry(
                            path,
                            size,
                            mtime_ns,
                            identity,
                            fingerprint=fingerprint,
                        ),
                    )
                )
            else:
                changes.append(IndexChange(path, "unchanged", old_entry=old))
        return changes

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    def add_warning(self, warning: str) -> None:
        if warning not in self.warnings:
            self.warnings.append(warning)


def stable_file_identity(
    *,
    relative_path: str,
    stat_result: os.stat_result,
    fingerprint: str | None,
) -> tuple[str, str, str]:
    """Return the strongest identity exposed by the current platform."""
    if stat_result.st_ino:
        if os.name == "nt":
            return (
                f"windows:{stat_result.st_dev:x}:{stat_result.st_ino:x}",
                "windows_file_id",
                "high",
            )
        return (
            f"posix:{stat_result.st_dev:x}:{stat_result.st_ino:x}",
            "posix_dev_ino",
            "high",
        )
    payload = "\0".join(
        (
            relative_path,
            str(stat_result.st_size),
            str(stat_result.st_mtime_ns),
            fingerprint or "unverified",
        )
    )
    return (
        f"fallback:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}",
        "path_metadata_fingerprint",
        "medium" if fingerprint else "low",
    )
