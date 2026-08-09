"""Research feature service layer.

Centralizes Research feature logic so CLI and API share the same implementation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy.exc import IntegrityError

from researchtrace.exceptions import RunNotFoundError
from researchtrace.storage.research_repository import (
    ExperimentGroupRepository,
    FailureMemoryRepository,
    ResearchDecisionRepository,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.orm import Session

    from researchtrace.domain.research import (
        ExperimentGroup,
        FailureMemory,
        ResearchDecision,
    )


class ResearchService:
    """Service for research features (groups, decisions, failures)."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._groups = ExperimentGroupRepository(session)
        self._decisions = ResearchDecisionRepository(session)
        self._failures = FailureMemoryRepository(session)

    # --- Groups ---
    def create_group(
        self, name: str, group_type: str = "custom", description: str | None = None
    ) -> ExperimentGroup:
        return self._groups.create(name=name, group_type=group_type, description=description)

    def list_groups(self) -> Sequence[ExperimentGroup]:
        return self._groups.get_all()

    def get_group(self, group_id: str) -> ExperimentGroup | None:
        return self._groups.get(group_id)

    def add_run_to_group(self, group_id: str, run_id: str, role: str | None = None) -> None:
        group = self._groups.get(group_id)
        if not group:
            raise RunNotFoundError(f"Group '{group_id}' not found")
        # Prevent duplicate membership
        for member in group.members:
            if member.run_id == run_id:
                return  # Already a member
        try:
            self._groups.add_run(group.id, run_id, role=role)
        except IntegrityError:
            self._session.rollback()
            # Already exists - idempotent success

    def remove_run_from_group(self, group_id: str, run_id: str) -> bool:
        group = self._groups.get(group_id)
        if not group:
            return False
        for member in group.members:
            if member.run_id.startswith(run_id):
                self._session.delete(member)
                self._session.flush()
                return True
        return False

    def delete_group(self, group_id: str) -> bool:
        group = self._groups.get(group_id)
        if not group:
            return False
        self._session.delete(group)
        self._session.flush()
        return True

    # --- Decisions ---
    def create_decision(self, question: str, decision: str, **kwargs) -> ResearchDecision:
        return self._decisions.create(question=question, decision=decision, **kwargs)

    def list_decisions(self) -> Sequence[ResearchDecision]:
        return self._decisions.get_all()

    def get_decision(self, decision_id: str) -> ResearchDecision | None:
        return self._decisions.get(decision_id)

    def link_evidence(
        self, decision_id: str, run_id: str, evidence_type: str = "supporting"
    ) -> None:
        from researchtrace.services.entity_resolver import EntityResolver

        resolver = EntityResolver()
        decision = resolver.resolve_decision(self._session, decision_id)
        run = resolver.resolve_run(self._session, run_id)
        # Prevent duplicate evidence
        for ev in decision.evidence_links:
            if ev.run_id == run.id and ev.evidence_type == evidence_type:
                return
        try:
            self._decisions.add_evidence(decision.id, run.id, evidence_type=evidence_type)
        except IntegrityError:
            self._session.rollback()
            # Already exists - idempotent success

    def unlink_evidence(self, decision_id: str, run_id: str) -> bool:
        """Remove evidence link between decision and run."""
        from researchtrace.services.entity_resolver import EntityResolver

        resolver = EntityResolver()
        decision = resolver.resolve_decision(self._session, decision_id)
        run = resolver.resolve_run(self._session, run_id)
        for ev in decision.evidence_links:
            if ev.run_id == run.id:
                self._session.delete(ev)
                self._session.flush()
                return True
        return False

    def supersede_decision(self, decision_id: str) -> bool:
        decision = self._decisions.get(decision_id)
        if not decision:
            return False
        decision.status = "superseded"
        self._session.flush()
        return True

    def delete_decision(self, decision_id: str) -> bool:
        decision = self._decisions.get(decision_id)
        if not decision:
            return False
        self._session.delete(decision)
        self._session.flush()
        return True

    # --- Failures ---
    def create_failure(self, category: str, **kwargs) -> FailureMemory:
        run_id = kwargs.get("run_id")
        if run_id is not None:
            from researchtrace.services.entity_resolver import EntityResolver

            run = EntityResolver().resolve_run(self._session, str(run_id))
            kwargs["run_id"] = run.id
        return self._failures.create(failure_category=category, **kwargs)

    def list_failures(self) -> Sequence[FailureMemory]:
        return self._failures.get_all()

    def get_failure(self, failure_id: str) -> FailureMemory | None:
        return self._failures.get(failure_id)

    def update_failure(self, failure_id: str, **kwargs) -> bool:
        failure = self._failures.get(failure_id)
        if not failure:
            return False
        for key, value in kwargs.items():
            if hasattr(failure, key) and value is not None:
                setattr(failure, key, value)
        failure.updated_at = datetime.now(timezone.utc)
        self._session.flush()
        return True

    def delete_failure(self, failure_id: str) -> bool:
        failure = self._failures.get(failure_id)
        if not failure:
            return False
        self._session.delete(failure)
        self._session.flush()
        return True
