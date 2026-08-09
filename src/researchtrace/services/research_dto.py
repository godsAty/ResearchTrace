"""Research feature DTOs for consistent API responses."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


SCHEMA_VERSION = 1


class PaginationMeta(BaseModel):
    """Pagination metadata."""
    total: int
    page: int = 1
    page_size: int = 50
    total_pages: int = 1


class ApiError(BaseModel):
    """Standard error response."""
    code: str
    message: str
    details: Optional[dict[str, Any]] = None


# --- Groups ---
class GroupCreate(BaseModel):
    name: str
    group_type: str = "custom"
    description: Optional[str] = None


class GroupUpdate(BaseModel):
    name: Optional[str] = None
    group_type: Optional[str] = None
    description: Optional[str] = None


class GroupMemberResponse(BaseModel):
    run_id: str
    role: Optional[str] = None
    added_at: Optional[datetime] = None


class GroupResponse(BaseModel):
    id: str
    name: str
    group_type: str
    description: Optional[str] = None
    member_count: int = 0
    members: list[GroupMemberResponse] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class GroupListResponse(BaseModel):
    schema_version: int = SCHEMA_VERSION
    data: list[GroupResponse]
    pagination: PaginationMeta


# --- Decisions ---
class DecisionCreate(BaseModel):
    question: str
    decision: str
    rationale: Optional[str] = None


class DecisionUpdate(BaseModel):
    question: Optional[str] = None
    decision: Optional[str] = None
    rationale: Optional[str] = None
    status: Optional[str] = None


class DecisionEvidenceResponse(BaseModel):
    run_id: str
    evidence_type: str = "supporting"
    notes: Optional[str] = None


class DecisionResponse(BaseModel):
    id: str
    question: str
    decision: str
    rationale: Optional[str] = None
    status: str = "active"
    superseded_by: Optional[str] = None
    evidence: list[DecisionEvidenceResponse] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DecisionListResponse(BaseModel):
    schema_version: int = SCHEMA_VERSION
    data: list[DecisionResponse]
    pagination: PaginationMeta


# --- Failures ---
class FailureCreate(BaseModel):
    title: Optional[str] = None
    category: str = "unknown"
    symptom: Optional[str] = None
    root_cause: Optional[str] = None
    attempt: Optional[str] = None
    result: Optional[str] = None
    retry_condition: Optional[str] = None
    run_id: Optional[str] = None


class FailureUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    symptom: Optional[str] = None
    root_cause: Optional[str] = None
    attempt: Optional[str] = None
    result: Optional[str] = None
    retry_condition: Optional[str] = None
    status: Optional[str] = None


class FailureResponse(BaseModel):
    id: str
    title: Optional[str] = None
    category: str
    symptom: Optional[str] = None
    root_cause: Optional[str] = None
    attempt: Optional[str] = None
    result: Optional[str] = None
    retry_condition: Optional[str] = None
    run_id: Optional[str] = None
    status: str = "active"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class FailureListResponse(BaseModel):
    schema_version: int = SCHEMA_VERSION
    data: list[FailureResponse]
    pagination: PaginationMeta
