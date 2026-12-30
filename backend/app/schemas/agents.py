from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentCreate(BaseModel):
    organization_id: UUID
    name: str = Field(min_length=1, max_length=200)
    client_type: str = Field(default="mcp", min_length=1, max_length=100)
    description: str | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    client_type: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["repo:read", "context:read"])
    allowed_repository_ids: list[UUID] | None = None
    expires_at: datetime | None = None


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    agent_id: UUID
    name: str
    key_prefix: str
    scopes: list[str]
    allowed_repository_ids: list[UUID] | None
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyIssuedResponse(ApiKeyResponse):
    """Returned exactly once upon creation or rotation."""

    api_key: str
