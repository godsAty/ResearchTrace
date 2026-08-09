"""Content-addressed object store for ResearchTrace artifacts."""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from researchtrace.exceptions import StorageError


class ObjectStore:
    """Content-addressed object store using SHA-256 checksums."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _object_path(self, checksum: str) -> Path:
        """Get the storage path for a given checksum."""
        return self.root / checksum[:2] / checksum[2:]

    def store(self, source: Path) -> str:
        """Store a file and return its SHA-256 checksum.

        Uses atomic write-through: writes to a temp file then renames.
        Deduplicates identical files.
        """
        checksum = self._compute_checksum(source)
        dest = self._object_path(checksum)
        if dest.exists():
            return checksum
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: temp file then rename
        tmp_fd, tmp_path = tempfile.mkstemp(dir=dest.parent, suffix=".tmp")
        os.close(tmp_fd)  # Close the fd immediately; we use shutil.copy2 below
        try:
            tmp_file = Path(tmp_path)
            shutil.copy2(source, tmp_file)
            # Verify checksum of copied file
            if self._compute_checksum(tmp_file) != checksum:
                raise StorageError("Checksum mismatch after copy")
            tmp_file.rename(dest)
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise
        return checksum

    def store_bytes(self, data: bytes) -> str:
        """Store raw bytes and return its SHA-256 checksum."""
        checksum = hashlib.sha256(data).hexdigest()
        dest = self._object_path(checksum)
        if dest.exists():
            return checksum
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_fd, tmp_path = tempfile.mkstemp(dir=dest.parent, suffix=".tmp")
        os.close(tmp_fd)  # Close the fd immediately; we use write_bytes below
        try:
            tmp_file = Path(tmp_path)
            tmp_file.write_bytes(data)
            tmp_file.rename(dest)
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise
        return checksum

    def retrieve(self, checksum: str) -> Path:
        """Get the path to a stored object. Raises StorageError if not found."""
        path = self._object_path(checksum)
        if not path.exists():
            raise StorageError(f"Object not found: {checksum[:12]}...")
        return path

    def exists(self, checksum: str) -> bool:
        """Check if an object exists in the store."""
        return self._object_path(checksum).exists()

    @staticmethod
    def _compute_checksum(path: Path) -> str:
        """Compute SHA-256 checksum of a file."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    def total_size(self) -> int:
        """Get total size of all stored objects."""
        total = 0
        for p in self.root.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
        return total

    def object_count(self) -> int:
        """Count stored objects."""
        count = 0
        for p in self.root.rglob("*"):
            if p.is_file() and not p.name.endswith(".tmp"):
                count += 1
        return count
