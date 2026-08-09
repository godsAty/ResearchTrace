"""Shared, validated Run ID resolution for every run-scoped surface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from researchtrace.exceptions import InvalidRunIdError, RunNotFoundError
from researchtrace.storage.repositories import RunRepository

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from researchtrace.domain.models import Run
MIN_RUN_ID_PREFIX_LENGTH = 4
MAX_RUN_ID_LENGTH = 36
_UUID_LAYOUT = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


@dataclass(frozen=True)
class RunIdentifier:
    """A canonical UUID or structurally valid canonical-UUID prefix."""

    value: str

    @classmethod
    def parse(cls, raw: str) -> RunIdentifier:
        if not isinstance(raw, str) or raw != raw.strip():
            raise InvalidRunIdError("Run ID contains leading or trailing whitespace.")
        if not MIN_RUN_ID_PREFIX_LENGTH <= len(raw) <= MAX_RUN_ID_LENGTH:
            raise InvalidRunIdError(
                f"Run ID must be {MIN_RUN_ID_PREFIX_LENGTH}-{MAX_RUN_ID_LENGTH} characters."
            )
        if len(raw) == 32 and all(character in _HEX_DIGITS for character in raw):
            return cls(raw.lower())
        for position, character in enumerate(raw):
            expected = _UUID_LAYOUT[position]
            if expected == "-":
                if character != "-":
                    raise InvalidRunIdError("Run ID hyphens are not in canonical UUID positions.")
            elif character not in _HEX_DIGITS:
                raise InvalidRunIdError("Run ID contains a non-hexadecimal character.")
        return cls(raw.lower())


class RunResolver:
    """Resolve validated identifiers against one database session."""

    def __init__(self, session: Session) -> None:
        self._repository = RunRepository(session)

    def resolve(self, raw: str) -> Run:
        identifier = RunIdentifier.parse(raw)
        run = self._repository.get_by_prefix(identifier.value)
        if run is None:
            raise RunNotFoundError("No run matches the supplied Run ID.")
        return run


def resolve_run_id(session: Session, prefix: str) -> Run:
    """Compatibility entry point used by existing services."""
    return RunResolver(session).resolve(prefix)
