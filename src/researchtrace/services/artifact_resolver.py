"""Unified artifact ID resolver.

Supports canonical UUID, hyphenless UUID, and unique prefix resolution.
All Artifact ID lookups should go through this module.
"""
from __future__ import annotations

import re
from typing import Optional

from sqlalchemy.orm import Session

from researchtrace.domain.models import Artifact
from researchtrace.exceptions import ArtifactError

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_HEX32_RE = re.compile(r"^[0-9a-f]{32}$", re.I)


class ArtifactNotFoundError(ArtifactError):
    """Artifact not found."""
    pass


class AmbiguousArtifactIdError(ArtifactError):
    """Artifact prefix matches multiple artifacts."""
    def __init__(self, message: str, candidate_count: int = 0):
        super().__init__(message)
        self.candidate_count = candidate_count


class InvalidArtifactIdError(ArtifactError):
    """Invalid artifact ID format."""
    pass


def resolve_artifact_id(session: Session, raw: str) -> Artifact:
    """Resolve an artifact by canonical UUID, hex32, or unique prefix.

    Raises:
        InvalidArtifactIdError: empty/whitespace-only input.
        ArtifactNotFoundError: no match.
        AmbiguousArtifactIdError: prefix matches >1 artifact.
    """
    if not raw or not raw.strip():
        raise InvalidArtifactIdError("Artifact ID cannot be empty")

    raw = raw.strip()

    # Canonical UUID
    if _UUID_RE.match(raw):
        art = session.query(Artifact).filter(Artifact.id == raw).first()
        if art:
            return art
        raise ArtifactNotFoundError(f"Artifact {raw[:12]}... not found")

    # Hyphenless 32-hex UUID
    if _HEX32_RE.match(raw):
        art = session.query(Artifact).filter(Artifact.id == raw).first()
        if art:
            return art
        raise ArtifactNotFoundError(f"Artifact {raw[:12]}... not found")

    # Unique prefix (minimum 8 chars)
    if len(raw) < 8:
        raise InvalidArtifactIdError(
            f"Artifact prefix must be at least 8 characters, got {len(raw)}"
        )

    # Escape SQL wildcards
    escaped = raw.replace("%", "\\%").replace("_", "\\_")
    matches = session.query(Artifact).filter(Artifact.id.like(f"{escaped}%")).all()

    if len(matches) == 0:
        raise ArtifactNotFoundError(f"Artifact prefix {raw} not found")
    if len(matches) > 1:
        raise AmbiguousArtifactIdError(
            f"Ambiguous artifact prefix {raw}: {len(matches)} matches",
            candidate_count=len(matches),
        )
    return matches[0]
