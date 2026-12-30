from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.impact.service import UNTRUSTED_DATA_NOTICE
from app.models.enums import FreshnessStatus


class CheckpointCreate(BaseModel):
    repository_id: UUID
    branch: str | None = Field(default=None, max_length=255)
    commit_sha: str | None = Field(default=None, max_length=64)
    task_id: str = Field(min_length=1, max_length=128)
    working_tree_dirty: bool = False
    task_title: str = Field(min_length=1, max_length=300)
    task_objective: str = Field(min_length=1)
    completed_work: list[str] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)
    modified_symbols: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    session_id: UUID | None = None


class CheckpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    repository_id: UUID
    branch_id: UUID | None
    commit_sha: str | None
    task_id: str
    working_tree_dirty: bool
    developer_id: UUID | None
    agent_id: UUID | None
    task_title: str
    task_objective: str
    completed_work: list[str]
    modified_files: list[str]
    modified_symbols: list[str]
    decisions: list[str]
    blockers: list[str]
    unresolved_questions: list[str]
    dependencies: list[str]
    next_steps: list[str]
    checkpoint_status: str
    supersedes_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CheckpointRecoverRequest(BaseModel):
    repository_id: UUID
    branch: str | None = Field(default=None, max_length=255)
    task_id: str | None = Field(default=None, max_length=128)
    current_commit_sha: str | None = Field(default=None, max_length=64)


class CheckpointRecoverResponse(BaseModel):
    checkpoint: dict[str, Any]
    current_commit_sha: str | None
    commit_drift: bool
    needs_revalidation: bool
    freshness_status: FreshnessStatus = FreshnessStatus.UNKNOWN
    warnings: list[str]
    impact_warnings: list[dict[str, Any]] = Field(default_factory=list)
    untrusted_data: bool = True
    trust_notice: str = UNTRUSTED_DATA_NOTICE
