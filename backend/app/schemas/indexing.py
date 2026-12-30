from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import JobStatus


class IndexRequest(BaseModel):
    branch: str | None = Field(default=None, min_length=1, max_length=255)
    commit_sha: str | None = Field(default=None, min_length=4, max_length=64)


class IndexingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    repository_id: UUID
    branch_name: str
    commit_sha: str
    job_type: str
    status: JobStatus
    attempts: int
    max_attempts: int
    error_category: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class BranchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repository_id: UUID
    name: str
    latest_commit_sha: str | None
    last_indexed_commit_sha: str | None
    sync_status: str
    updated_at: datetime


class WebhookAckResponse(BaseModel):
    status: str
    delivery_id: str
    event_type: str
    job_id: UUID | None = None
