from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RepositoryCreate(BaseModel):
    organization_id: UUID
    provider_repo_id: str = Field(min_length=1, max_length=128)
    owner: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    default_branch: str = Field(default="main", min_length=1, max_length=255)
    visibility: str = Field(default="private", pattern=r"^(public|private|internal)$")
    clone_url: str | None = Field(default=None, max_length=500)


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    provider: str
    provider_repo_id: str
    owner: str
    name: str
    full_name: str
    default_branch: str
    visibility: str
    last_indexed_commit: str | None
    index_status: str
    index_coverage: dict[str, Any]
    created_at: datetime
    updated_at: datetime
