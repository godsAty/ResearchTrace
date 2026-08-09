"""Repositories for research features."""
from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy.orm import Session

from researchtrace.domain.research import (
    ExperimentGroup,
    ExperimentGroupMember,
    ResearchDecision,
    DecisionEvidence,
    FailureMemory,
)


class ExperimentGroupRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, name: str, group_type: str = "custom", description: Optional[str] = None) -> ExperimentGroup:
        group = ExperimentGroup(name=name, group_type=group_type, description=description)
        self._session.add(group)
        self._session.flush()
        return group

    def get_all(self) -> Sequence[ExperimentGroup]:
        return self._session.query(ExperimentGroup).all()

    def get(self, group_id: str) -> Optional[ExperimentGroup]:
        return self._session.query(ExperimentGroup).filter(ExperimentGroup.id == group_id).first()

    def add_run(self, group_id: str, run_id: str, role: Optional[str] = None) -> ExperimentGroupMember:
        member = ExperimentGroupMember(group_id=group_id, run_id=run_id, role=role)
        self._session.add(member)
        self._session.flush()
        return member


class ResearchDecisionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, question: str, decision: str, **kwargs: object) -> ResearchDecision:
        obj = ResearchDecision(question=question, decision=decision, **kwargs)  # type: ignore[arg-type]
        self._session.add(obj)
        self._session.flush()
        return obj

    def get_all(self) -> Sequence[ResearchDecision]:
        return self._session.query(ResearchDecision).all()

    def get(self, decision_id: str) -> Optional[ResearchDecision]:
        return self._session.query(ResearchDecision).filter(ResearchDecision.id == decision_id).first()

    def add_evidence(self, decision_id: str, run_id: str, evidence_type: str = "supporting") -> DecisionEvidence:
        link = DecisionEvidence(decision_id=decision_id, run_id=run_id, evidence_type=evidence_type)
        self._session.add(link)
        self._session.flush()
        return link


class FailureMemoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, failure_category: str, **kwargs: object) -> FailureMemory:
        obj = FailureMemory(failure_category=failure_category, **kwargs)  # type: ignore[arg-type]
        self._session.add(obj)
        self._session.flush()
        return obj

    def get_all(self) -> Sequence[FailureMemory]:
        return self._session.query(FailureMemory).all()

    def get(self, failure_id: str) -> Optional[FailureMemory]:
        return self._session.query(FailureMemory).filter(FailureMemory.id == failure_id).first()
