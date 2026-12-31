from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.impact.service import UNTRUSTED_DATA_NOTICE
from app.models.enums import ContextType, FreshnessStatus, SourceType, VerificationStatus


class ContextCreate(BaseModel):
    repository_id: UUID
    branch: str | None = Field(default=None, max_length=255)
    context_type: ContextType
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1)
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    source_type: SourceType
    source_reference: str = Field(min_length=1, max_length=512)
    verification_status: VerificationStatus | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    valid_from_commit: str | None = Field(default=None, max_length=64)
    supersedes_id: UUID | None = None
    scope: Literal["shared", "private"] = "shared"
    decision_rationale: str | None = Field(default=None, max_length=4000)
    rejected_alternatives: list[str] = Field(default_factory=list)
    related_files: list[str] = Field(default_factory=list)
    related_symbols: list[str] = Field(default_factory=list)


class ContextVerifyRequest(BaseModel):
    verification_status: VerificationStatus


class ContextResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    repository_id: UUID
    branch_id: UUID | None
    context_type: ContextType
    title: str
    content: str
    structured_payload: dict[str, Any]
    source_type: SourceType
    source_reference: str
    verification_status: VerificationStatus
    confidence: float | None
    valid_from_commit: str | None
    invalidated_by_commit: str | None
    supersedes_id: UUID | None
    scope: str
    created_by_user_id: UUID | None
    created_by_agent_id: UUID | None
    created_at: datetime
    updated_at: datetime
    freshness_status: FreshnessStatus = FreshnessStatus.UNKNOWN
    linked_entity_ids: list[UUID] = Field(default_factory=list)
    decision_rationale: str | None = None
    rejected_alternatives: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _extract_structured_rationale(self) -> "ContextResponse":
        payload = self.structured_payload or {}
        if self.decision_rationale is None and isinstance(payload.get("decision_rationale"), str):
            self.decision_rationale = payload["decision_rationale"]
        if not self.rejected_alternatives and isinstance(
            payload.get("rejected_alternatives"), list
        ):
            self.rejected_alternatives = [str(x) for x in payload["rejected_alternatives"]]
        return self


class ContextConflictCreate(BaseModel):
    repository_id: UUID
    record_a_id: UUID
    record_b_id: UUID
    reason: str = Field(min_length=1, max_length=2000)


class ContextConflictResolveRequest(BaseModel):
    winning_record_id: UUID | None = None
    resolution_note: str | None = Field(default=None, max_length=2000)


class ContextConflictResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    repository_id: UUID
    record_a_id: UUID
    record_b_id: UUID
    reason: str
    status: str
    resolved_by_user_id: UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ContextRetrieveRequest(BaseModel):
    repository_id: UUID
    branch: str | None = Field(default=None, max_length=255)
    commit_sha: str | None = Field(default=None, max_length=64)
    task: str = Field(default="", max_length=2000)
    files: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)
    max_items: int = Field(default=20, ge=1, le=100)
    token_budget: int | None = Field(default=None, ge=1)
    previous_package_version: str | None = Field(default=None, max_length=64)
    compress: bool = True
    use_cache: bool = True


class ContextRetrieveResponse(BaseModel):
    repository_snapshot: dict[str, Any]
    package_version: str = ""
    delta: dict[str, Any] | None = None
    items: list[dict[str, Any]]
    matched_symbols: list[dict[str, Any]]
    warnings: list[str]
    impact_warnings: list[dict[str, Any]] = Field(default_factory=list)
    untrusted_data: bool = True
    trust_notice: str = UNTRUSTED_DATA_NOTICE
    token_metadata: dict[str, Any]
