from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.impact.service import UNTRUSTED_DATA_NOTICE


class ImpactWarningResponse(BaseModel):
    id: UUID
    repository_id: UUID
    change_set_id: UUID
    commit_sha: str
    affected_entity_id: UUID
    affected_stable_key: str
    file_path: str
    symbol_name: str | None
    entity_type: str
    severity: str
    evidence_path: list[str]
    impacted_task_ids: list[str] = Field(default_factory=list)
    impacted_agent_ids: list[str] = Field(default_factory=list)
    impacted_context_ids: list[str] = Field(default_factory=list)
    acknowledged: bool = False
    acknowledged_at: datetime | None = None


class ImpactListResponse(BaseModel):
    repository_id: UUID
    branch: str
    commit_sha: str | None
    items: list[ImpactWarningResponse]
    total: int
    untrusted_data: bool = True
    trust_notice: str = UNTRUSTED_DATA_NOTICE


class ImpactAcknowledgeRequest(BaseModel):
    task_id: str | None = Field(default=None, max_length=128)


class ImpactAcknowledgeResponse(BaseModel):
    impact_id: UUID
    acknowledgement_id: UUID
    actor_user_id: UUID | None
    actor_agent_id: UUID | None
    task_id: str | None
    acknowledged_at: datetime
