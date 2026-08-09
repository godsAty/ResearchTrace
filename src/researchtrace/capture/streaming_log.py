"""Streaming log capture for long-running experiments.

Writes logs to project-internal temporary files instead of system temp.
Supports incremental redaction and metric extraction.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


@dataclass
class StreamingLogConfig:
    """Configuration for streaming log capture."""
    project_root: Path
    tail_buffer_size: int = 1000
    redact: bool = True


class StreamingLogWriter:
    """Writes log lines to a project-internal temporary file."""

    def __init__(
        self,
        stream_name: str,
        config: StreamingLogConfig,
        *,
        run_id: str,
    ) -> None:
        if stream_name not in {"stdout", "stderr"}:
            raise ValueError(f"Unsupported log stream: {stream_name}")
        if not run_id or re.fullmatch(r"[A-Za-z0-9-]+", run_id) is None:
            raise ValueError("run_id must contain only letters, digits, and hyphens")
        self.stream_name = stream_name
        self.run_id = run_id
        self.config = config
        self._tmp_file: IO[str] | None = None
        self._tmp_path: Path | None = None
        self._line_count = 0
        self._byte_count = 0
        self._tail_buffer: list[str] = []
        self._lock = threading.Lock()
        self._finalized = False
        self._checksum: str | None = None

    def start(self) -> None:
        """Create project-internal temporary file for streaming."""
        tmp_dir = self.config.project_root / ".researchtrace" / "tmp" / "logs"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        nonce = secrets.token_hex(8)
        filename = f"{self.run_id}_{self.stream_name}_{timestamp}_{nonce}.log"
        self._tmp_path = tmp_dir / filename

        self._tmp_file = open(  # noqa: SIM115 - intentionally held open while streaming
            self._tmp_path,
            "w",
            encoding="utf-8",
            errors="replace",
            buffering=1,
        )

    def write_line(self, line: str) -> None:
        """Write a single line to the streaming log."""
        if self._tmp_file is None or self._finalized:
            return
        with self._lock:
            if self.config.redact:
                from researchtrace.security.redactor import LogRedactor
                redactor = LogRedactor(enabled=True)
                line = redactor.redact(line)
            self._tmp_file.write(line + "\n")
            self._line_count += 1
            self._byte_count += len(line.encode("utf-8")) + 1
            self._tail_buffer.append(line)
            if len(self._tail_buffer) > self.config.tail_buffer_size:
                self._tail_buffer.pop(0)

    def finalize(self) -> tuple[int, int, Path | None, str | None]:
        """Finalize the log file with fsync and checksum.

        Returns:
            (line_count, byte_count, path, checksum)
        """
        with self._lock:
            self._finalized = True
            if self._tmp_file:
                self._tmp_file.flush()
                os.fsync(self._tmp_file.fileno())
                self._tmp_file.close()

                # Compute checksum
                self._checksum = self._compute_checksum(self._tmp_path)

                return self._line_count, self._byte_count, self._tmp_path, self._checksum
            return 0, 0, None, None

    def get_tail(self, n: int = 100) -> list[str]:
        """Get the last N lines from the tail buffer."""
        with self._lock:
            return list(self._tail_buffer[-n:])

    @property
    def is_finalized(self) -> bool:
        """Check if the log has been finalized."""
        return self._finalized

    @property
    def checksum(self) -> str | None:
        """Get the checksum of the finalized log."""
        return self._checksum

    @property
    def path(self) -> Path:
        """Return the active project-local path after the writer has started."""
        if self._tmp_path is None:
            raise RuntimeError("Streaming log writer has not been started")
        return self._tmp_path

    def cleanup(self) -> None:
        """Remove the temporary log file."""
        if self._tmp_path and self._tmp_path.exists():
            self._tmp_path.unlink(missing_ok=True)

    @staticmethod
    def _compute_checksum(path: Path) -> str:
        """Compute SHA-256 checksum of a file."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()


def read_log_file(path: Path, offset: int = 0, limit: int = 1000) -> tuple[list[str], bool, int]:
    """Read lines from a log file with offset and limit.

    Returns:
        (lines, has_more, total_lines)
    """
    lines: list[str] = []
    total_lines = 0

    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            # Count total lines first (bounded scan)
            for _ in f:
                total_lines += 1

        # Read requested range
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i >= offset:
                    lines.append(line.rstrip("\n"))
                    if len(lines) >= limit:
                        break
    except OSError:
        pass

    has_more = offset + limit < total_lines
    return lines, has_more, total_lines


def tail_log_file(path: Path, n: int = 100) -> list[str]:
    """Read the last N lines from a log file efficiently."""
    try:
        with open(path, "rb") as f:
            # Seek to end and read backwards
            f.seek(0, 2)
            file_size = f.tell()

            if file_size == 0:
                return []

            # Read in chunks from end
            chunk_size = 8192
            lines = []
            pos = file_size

            while pos > 0 and len(lines) < n + 1:
                read_size = min(chunk_size, pos)
                pos -= read_size
                f.seek(pos)
                chunk = f.read(read_size).decode("utf-8", errors="replace")
                chunk_lines = chunk.split("\n")
                lines = chunk_lines + lines

            # Remove empty first element if chunk started mid-line
            if lines and lines[0] == "":
                lines = lines[1:]

            # Remove empty last element if file ends with newline
            if lines and lines[-1] == "":
                lines = lines[:-1]

            # Return last n lines
            return lines[-n:] if len(lines) > n else lines
    except OSError:
        return []


def search_log_file(path: Path, query: str, max_bytes: int = 10_000_000,
                    max_matches: int = 1000, max_line_length: int = 10000) -> list[dict]:
    """Search a log file for a query string.

    Returns list of {line_number, text, match_position}.
    """
    results = []
    bytes_read = 0

    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line_num, line in enumerate(f, 1):
                bytes_read += len(line.encode("utf-8"))
                if bytes_read > max_bytes:
                    break

                if len(line) > max_line_length:
                    line = line[:max_line_length] + "...[truncated]"

                if query.lower() in line.lower():
                    results.append({
                        "line_number": line_num,
                        "text": line.rstrip("\n"),
                        "match_position": line.lower().find(query.lower()),
                    })
                    if len(results) >= max_matches:
                        break
    except OSError:
        pass

    return results


def get_log_metadata(path: Path) -> dict:
    """Get metadata about a log file."""
    if not path.exists():
        return {"exists": False}

    try:
        stat = path.stat()
        # Count lines
        line_count = 0
        with open(path, "rb") as f:
            for _ in f:
                line_count += 1

        # Compute checksum
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)

        return {
            "exists": True,
            "size_bytes": stat.st_size,
            "line_count": line_count,
            "checksum": h.hexdigest(),
            "encoding": "utf-8",
        }
    except OSError:
        return {"exists": True, "error": "cannot read"}
