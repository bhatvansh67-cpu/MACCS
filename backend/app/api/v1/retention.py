from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin
from app.domain.retention.service import erase_repository_data, run_retention
from app.models.enums import MemberRole
from app.models.identity import Repository, RetentionPolicy

router = APIRouter(prefix="/retention", tags=["retention"])


class PolicyIn(BaseModel):
    organization_id: UUID
    context_retention_days: int | None = Field(default=None, ge=1)
    audit_retention_days: int | None = Field(default=None, ge=30)


class RunIn(BaseModel):
    organization_id: UUID


def _admin(actor: ActorContext, org_id: UUID) -> None:
    if org_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    require_org_admin(actor, org_id)


@router.put("/policy")
async def set_policy(
    payload: PolicyIn,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, int | None]:
    _admin(actor, payload.organization_id)
    pol = (
        await db.execute(
            select(RetentionPolicy).where(
                RetentionPolicy.organization_id == payload.organization_id
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        pol = RetentionPolicy(organization_id=payload.organization_id)
        db.add(pol)
    pol.context_retention_days = payload.context_retention_days
    pol.audit_retention_days = payload.audit_retention_days
    await record_audit(
        db,
        organization_id=payload.organization_id,
        actor=actor,
        action="retention.policy_set",
        resource_type="retention_policy",
        metadata=payload.model_dump(mode="json"),
    )
    await db.commit()
    return {
        "context_retention_days": pol.context_retention_days,
        "audit_retention_days": pol.audit_retention_days,
    }


@router.post("/run")
async def run_now(
    payload: RunIn,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, int]:
    _admin(actor, payload.organization_id)
    result = await run_retention(db, payload.organization_id)
    await record_audit(
        db,
        organization_id=payload.organization_id,
        actor=actor,
        action="retention.run",
        resource_type="retention_policy",
        metadata=dict(result),
    )
    await db.commit()
    return result


@router.delete("/repositories/{repository_id}/data", status_code=status.HTTP_204_NO_CONTENT)
async def erase_repo(
    repository_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    repo = (
        await db.execute(select(Repository).where(Repository.id == repository_id))
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    if actor.kind != "user" or actor.org_roles[repo.organization_id] != MemberRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Organization owner required"
        )
    await erase_repository_data(db, repo.id)
    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="retention.repository_erased",
        resource_type="repository",
        resource_id=str(repo.id),
    )
    await db.commit()
