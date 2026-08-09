"""Research differentiation models.

Experiment Groups, Research Decisions, Failure Memory.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Text, DateTime, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from researchtrace.domain.models import Base, GUID, generate_id, UTCDateTime


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ExperimentGroup(Base):
    """Groups of related runs for research organization."""
    __tablename__ = "experiment_groups"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    group_type: Mapped[str] = mapped_column(String(50), default="custom")  # baseline, ablation, model_family, dataset, paper_table, research_question
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    members: Mapped[list[ExperimentGroupMember]] = relationship("ExperimentGroupMember", back_populates="group", cascade="all, delete-orphan")


class ExperimentGroupMember(Base):
    """Association between experiment groups and runs.

    Unique constraint: (group_id, run_id) -- enforced at the service layer
    via ResearchService.add_run_to_group to prevent duplicate membership.
    """
    __tablename__ = "experiment_group_members"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    group_id: Mapped[str] = mapped_column(GUID(), ForeignKey("experiment_groups.id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # baseline, variant, control
    added_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)

    group: Mapped[ExperimentGroup] = relationship("ExperimentGroup", back_populates="members")


class ResearchDecision(Base):
    """Structured research decisions linked to evidence."""
    __tablename__ = "research_decisions"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejected_alternatives: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list
    review_condition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active, superseded, final
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now, onupdate=_utc_now)

    evidence_links: Mapped[list[DecisionEvidence]] = relationship("DecisionEvidence", back_populates="decision", cascade="all, delete-orphan")


class DecisionEvidence(Base):
    """Links a research decision to evidence runs.

    Unique constraint: (decision_id, run_id, evidence_type) -- enforced at
    the service layer via ResearchService.link_evidence to prevent duplicate
    evidence links of the same type.
    """
    __tablename__ = "decision_evidence"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    decision_id: Mapped[str] = mapped_column(GUID(), ForeignKey("research_decisions.id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(50), default="supporting")  # supporting, contradicting, neutral
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    decision: Mapped[ResearchDecision] = relationship("ResearchDecision", back_populates="evidence_links")


class FailureMemory(Base):
    """Records of experiment failures for learning."""
    __tablename__ = "failure_memory"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=generate_id)
    run_id: Mapped[Optional[str]] = mapped_column(GUID(), ForeignKey("runs.id"), nullable=True, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    failure_category: Mapped[str] = mapped_column(String(100), nullable=False)  # convergence, data, config, resource, code, unknown
    symptom: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    root_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attempt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_condition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utc_now)
    updated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime, nullable=True)
