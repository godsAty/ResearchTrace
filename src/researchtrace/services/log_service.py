"""Bounded live and finalized log reads driven by RunLog lifecycle state."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from researchtrace.domain.models import RunLog

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

MAX_SCAN_BYTES = 10_000_000
MAX_RETURN_BYTES = 1_000_000
MAX_LINE_BYTES = 16_384
MAX_TAIL_BYTES = 1_000_000


class LogService:
    """Resolve a RunLog source and return bounded, redacted log content."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.tmp_root = project_root / ".researchtrace" / "tmp" / "logs"
        self.object_root = project_root / ".researchtrace" / "objects"

    def read(
        self,
        session: Session,
        *,
        run_id: str,
        stream: str,
        offset: int,
        limit: int,
        tail: int | None,
        search: str | None,
    ) -> dict[str, object]:
        run_log = (
            session.query(RunLog)
            .filter(RunLog.run_id == run_id, RunLog.stream == stream)
            .first()
        )
        if run_log is None:
            return self._empty(run_id, stream, offset, limit, "missing", ["RunLog missing."])

        warnings: list[str] = []
        path, source = self._source_path(run_log, warnings)
        writing = run_log.state in {"writing", "finalizing"}
        finalized = run_log.state in {"finalized", "recovered"}
        total_lines: int | None = run_log.line_count if finalized else None
        if path is None:
            response = self._empty(
                run_id,
                stream,
                offset,
                limit,
                run_log.state,
                warnings,
            )
            response.update(
                {
                    "writing": writing,
                    "finalized": finalized,
                    "total_lines": total_lines,
                    "source": source,
                }
            )
            return response

        if tail is not None:
            lines = self._tail(path, tail, warnings)
            has_more = False
            next_offset = offset
            mode = "tail"
        elif search is not None:
            lines = self._search(path, search, limit, warnings)
            has_more = False
            next_offset = offset
            mode = "search"
        else:
            lines, has_more = self._page(path, offset, limit, warnings)
            next_offset = offset + len(lines)
            if total_lines is not None:
                has_more = has_more or next_offset < total_lines
            mode = "page"

        return {
            "run_id": run_id,
            "stream": stream,
            "state": run_log.state,
            "source": source,
            "mode": mode,
            "lines": lines,
            "offset": offset,
            "limit": limit,
            "returned": len(lines),
            "total_lines": total_lines,
            "has_more": has_more,
            "writing": writing,
            "finalized": finalized,
            "next_offset": next_offset,
            "warnings": warnings,
        }

    def _source_path(self, run_log: RunLog, warnings: list[str]) -> tuple[Path | None, str]:
        if run_log.state in {"writing", "finalizing", "failed"} and run_log.active_temp_path:
            path = self._safe_path(self.tmp_root, Path(run_log.active_temp_path))
            if path is not None and path.is_file():
                return path, "active_temp" if run_log.state != "failed" else "recovery_temp"
            warnings.append("Active log evidence is unavailable.")

        if run_log.state in {"finalized", "recovered"}:
            relative = run_log.object_store_path
            if relative is None and run_log.object_checksum:
                relative = f"{run_log.object_checksum[:2]}/{run_log.object_checksum[2:]}"
            if relative:
                path = self._safe_path(self.object_root, self.object_root / relative)
                if path is not None and path.is_file():
                    return path, "object_store"
            warnings.append("Final log object is unavailable.")

        if run_log.state == "failed" and not warnings:
            warnings.append(run_log.warning or "Log finalization failed.")
        elif run_log.warning:
            warnings.append(run_log.warning)
        return None, "unavailable"

    @staticmethod
    def _safe_path(root: Path, candidate: Path) -> Path | None:
        root_resolved = root.resolve()
        candidate_resolved = candidate.resolve()
        if not candidate_resolved.is_relative_to(root_resolved):
            return None
        return candidate_resolved

    @staticmethod
    def _empty(
        run_id: str,
        stream: str,
        offset: int,
        limit: int,
        state: str,
        warnings: list[str],
    ) -> dict[str, object]:
        return {
            "run_id": run_id,
            "stream": stream,
            "state": state,
            "source": "unavailable",
            "mode": "page",
            "lines": [],
            "offset": offset,
            "limit": limit,
            "returned": 0,
            "total_lines": None,
            "has_more": False,
            "writing": False,
            "finalized": False,
            "next_offset": offset,
            "warnings": warnings,
        }

    def _page(
        self,
        path: Path,
        offset: int,
        limit: int,
        warnings: list[str],
    ) -> tuple[list[str], bool]:
        lines: list[str] = []
        return_bytes = 0
        with path.open("rb") as handle:
            for line_number, text in self._bounded_lines(handle, warnings):
                if line_number <= offset:
                    continue
                encoded_size = len(text.encode("utf-8"))
                if return_bytes + encoded_size > MAX_RETURN_BYTES:
                    warnings.append("Response byte limit reached.")
                    return lines, True
                if len(lines) == limit:
                    return lines, True
                lines.append(text)
                return_bytes += encoded_size
        return lines, False

    def _search(
        self,
        path: Path,
        query: str,
        limit: int,
        warnings: list[str],
    ) -> list[str]:
        matches: list[str] = []
        return_bytes = 0
        lowered = query.casefold()
        with path.open("rb") as handle:
            for _, text in self._bounded_lines(handle, warnings):
                if lowered not in text.casefold():
                    continue
                encoded_size = len(text.encode("utf-8"))
                if return_bytes + encoded_size > MAX_RETURN_BYTES:
                    warnings.append("Search return byte limit reached.")
                    break
                matches.append(text)
                return_bytes += encoded_size
                if len(matches) == limit:
                    break
        return matches

    @staticmethod
    def _tail(path: Path, count: int, warnings: list[str]) -> list[str]:
        with path.open("rb") as handle:
            handle.seek(0, 2)
            size = handle.tell()
            start = max(0, size - MAX_TAIL_BYTES)
            handle.seek(start)
            data = handle.read(MAX_TAIL_BYTES)
        if start:
            first_newline = data.find(b"\n")
            data = b"" if first_newline < 0 else data[first_newline + 1 :]
            warnings.append("Tail scan was bounded to the final bytes of the log.")
        raw_lines = data.splitlines()
        lines = []
        for raw in raw_lines[-count:]:
            if len(raw) > MAX_LINE_BYTES:
                raw = raw[:MAX_LINE_BYTES]
                warnings.append("An oversized line was truncated.")
            lines.append(raw.decode("utf-8", errors="replace"))
        return lines

    @staticmethod
    def _bounded_lines(
        handle: BinaryIO,
        warnings: list[str],
    ):
        scanned = 0
        line_number = 0
        while scanned < MAX_SCAN_BYTES:
            chunk = handle.readline(MAX_LINE_BYTES + 1)
            if not chunk:
                return
            scanned += len(chunk)
            line_number += 1
            truncated = len(chunk) > MAX_LINE_BYTES and not chunk.endswith(b"\n")
            if truncated:
                visible = chunk[:MAX_LINE_BYTES]
                while scanned < MAX_SCAN_BYTES and not chunk.endswith(b"\n"):
                    chunk = handle.readline(min(8192, MAX_SCAN_BYTES - scanned))
                    if not chunk:
                        break
                    scanned += len(chunk)
                warnings.append("An oversized line was truncated.")
            else:
                visible = chunk
            yield line_number, visible.rstrip(b"\r\n").decode("utf-8", errors="replace")
        warnings.append("Log scan byte limit reached.")
