"""Unified entity ID resolution.

Supports canonical UUID, 32-char hex UUID, and unique prefix lookup.
Used by CLI, API, Export, and all services.
"""

from __future__ import annotations

from typing import TypeVar

from researchtrace.exceptions import (
    AmbiguousRunIdError,
    RunNotFoundError,
)

T = TypeVar("T")

# Valid hex characters for UUID
HEX_CHARS = set("0123456789abcdef")


def normalize_identifier(raw: str) -> str:
    """Normalize an entity identifier for consistent comparison."""
    return raw.strip().lower()


def validate_uuid_format(raw: str) -> bool:
    """Check if a string looks like a valid UUID (with or without hyphens)."""
    clean = raw.strip().replace("-", "")
    if len(clean) != 32:
        return False
    return all(c in HEX_CHARS for c in clean.lower())


def to_canonical_uuid(raw: str) -> str:
    """Convert a 32-char hex string to canonical UUID format."""
    clean = raw.strip().replace("-", "").lower()
    if len(clean) != 32:
        return raw
    return f"{clean[:8]}-{clean[8:12]}-{clean[12:16]}-{clean[16:20]}-{clean[20:]}"


def strip_hyphens(uuid_str: str) -> str:
    """Remove hyphens from a UUID string."""
    return uuid_str.replace("-", "")


class EntityResolver:
    """Resolve entity IDs from various formats to database objects."""

    def resolve_run(self, session, raw_id: str) -> object:
        """Resolve a run ID from canonical UUID, hex, or prefix."""
        from researchtrace.services.run_resolver import resolve_run_id

        return resolve_run_id(session, raw_id)

    def resolve_group(self, session, raw_id: str) -> object:
        """Resolve a group ID."""
        from researchtrace.storage.research_repository import ExperimentGroupRepository

        return self._resolve_research(session, ExperimentGroupRepository, raw_id, "Group")

    def resolve_decision(self, session, raw_id: str) -> object:
        """Resolve a decision ID."""
        from researchtrace.storage.research_repository import ResearchDecisionRepository

        return self._resolve_research(session, ResearchDecisionRepository, raw_id, "Decision")

    def resolve_failure(self, session, raw_id: str) -> object:
        """Resolve a failure ID."""
        from researchtrace.storage.research_repository import FailureMemoryRepository

        return self._resolve_research(session, FailureMemoryRepository, raw_id, "Failure")

    def resolve_artifact(self, session, raw_id: str) -> object:
        """Resolve an artifact ID from canonical UUID, hex, or unique prefix."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id

        return resolve_artifact_id(session, raw_id)

    def _resolve(self, session, repo_class, raw_id: str, entity_name: str):
        """Resolve using RunRepository (supports prefix)."""
        if not raw_id or not raw_id.strip():
            raise RunNotFoundError(f"{entity_name} ID cannot be empty.")

        clean = raw_id.strip()

        # Try exact UUID match first (with and without hyphens)
        repo = repo_class(session)
        entity = repo.get(clean)
        if entity:
            return entity

        # Try without hyphens (32-char hex)
        no_hyphens = strip_hyphens(clean)
        if len(no_hyphens) == 32 and validate_uuid_format(no_hyphens):
            canonical = to_canonical_uuid(no_hyphens)
            entity = repo.get(canonical)
            if entity:
                return entity

        # Try prefix match
        entity = repo.get_by_prefix(clean)
        if entity:
            return entity

        raise RunNotFoundError(f"{entity_name} '{clean}' not found.")

    def _resolve_research(self, session, repo_class, raw_id: str, entity_name: str):
        """Resolve research entities (groups, decisions, failures)."""
        if not raw_id or not raw_id.strip():
            raise RunNotFoundError(f"{entity_name} ID cannot be empty.")

        clean = raw_id.strip()
        repo = repo_class(session)

        # Try exact match
        entity = repo.get(clean)
        if entity:
            return entity

        # Try without hyphens
        no_hyphens = strip_hyphens(clean)
        if len(no_hyphens) == 32:
            canonical = to_canonical_uuid(no_hyphens)
            entity = repo.get(canonical)
            if entity:
                return entity

        # Try prefix search via all entities
        all_entities = repo.get_all()
        matches = [e for e in all_entities if e.id.startswith(clean)]
        if len(matches) == 1:
            return matches[0]
        elif len(matches) > 1:
            raise AmbiguousRunIdError(
                f"{entity_name} prefix '{clean}' matches {len(matches)} entities.",
                candidate_count=len(matches),
            )

        raise RunNotFoundError(f"{entity_name} '{clean}' not found.")
