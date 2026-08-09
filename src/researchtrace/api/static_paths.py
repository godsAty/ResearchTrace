"""Security boundary for packaged static files and SPA routes."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

_PERCENT_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
_ENCODED_SEPARATOR = re.compile(r"%(?:2f|5c)", re.IGNORECASE)


class StaticPathKind(str, Enum):
    """Classification of a request handled by the frontend boundary."""

    STATIC_FILE = "STATIC_FILE"
    SPA_ROUTE = "SPA_ROUTE"
    INVALID_PATH = "INVALID_PATH"
    NOT_FOUND = "NOT_FOUND"
    API_PATH = "API_PATH"


@dataclass(frozen=True)
class StaticPathResolution:
    """A classified request and, for files, its contained resolved path."""

    kind: StaticPathKind
    path: Path | None = None


def _strict_unquote(value: str) -> str | None:
    """Decode one URL layer, rejecting malformed percent escapes."""
    without_escapes = _PERCENT_ESCAPE.sub("", value)
    if "%" in without_escapes:
        return None
    try:
        return urllib.parse.unquote(value, encoding="utf-8", errors="strict")
    except UnicodeDecodeError:
        return None


def resolve_static_request(
    raw_path: str | bytes,
    static_root: Path,
) -> StaticPathResolution:
    """Classify a raw URL path without allowing it to cross ``static_root``."""
    if isinstance(raw_path, bytes):
        try:
            encoded = raw_path.decode("ascii")
        except UnicodeDecodeError:
            return StaticPathResolution(StaticPathKind.INVALID_PATH)
    else:
        encoded = raw_path

    encoded = encoded.split("?", 1)[0]
    if "\x00" in encoded or _ENCODED_SEPARATOR.search(encoded):
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    decoded = _strict_unquote(encoded)
    if decoded is None or "\x00" in decoded:
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    # A second decoding layer is never needed for packaged asset names. Reject it
    # so double-encoded traversal cannot become structural in another component.
    decoded_twice = _strict_unquote(decoded)
    if decoded_twice is None or decoded_twice != decoded:
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    if decoded.startswith("//") or decoded.startswith("\\") or "\\" in decoded:
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    relative = decoded[1:] if decoded.startswith("/") else decoded
    if relative.startswith("/") or re.match(r"^[A-Za-z]:", relative):
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    posix_path = PurePosixPath(relative)
    if any(part == ".." for part in posix_path.parts):
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    normalized = posix_path.as_posix()
    if normalized in (".", ""):
        return StaticPathResolution(StaticPathKind.SPA_ROUTE)
    if normalized == "api" or normalized.startswith("api/"):
        return StaticPathResolution(StaticPathKind.API_PATH)

    try:
        resolved_root = static_root.resolve(strict=True)
        candidate = (resolved_root / normalized).resolve(strict=False)
        candidate.relative_to(resolved_root)
    except (OSError, RuntimeError, ValueError):
        return StaticPathResolution(StaticPathKind.INVALID_PATH)

    if candidate.exists():
        if not candidate.is_file():
            return StaticPathResolution(StaticPathKind.NOT_FOUND)
        # resolve()+relative_to above also rejects a symlink whose target escapes.
        return StaticPathResolution(StaticPathKind.STATIC_FILE, candidate)

    # A missing path with a file extension is an asset miss, not a client route.
    if PurePosixPath(normalized).suffix:
        return StaticPathResolution(StaticPathKind.NOT_FOUND)
    return StaticPathResolution(StaticPathKind.SPA_ROUTE)
