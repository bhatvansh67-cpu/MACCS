from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext
from app.domain.context.service import resolve_branch
from app.domain.impact.service import acknowledge_impact, list_impact_warnings
from app.models.identity import Repository
from app.schemas.impact import (
    ImpactAcknowledgeRequest,
    ImpactAcknowledgeResponse,
    ImpactListResponse,
    ImpactWarningResponse,
)

router = APIRouter(prefix="/impact", tags=["impact"])


@router.get("/{repository_id}", response_model=ImpactListResponse)
async def list_repository_impacts(
    repository_id: UUID,
    branch: str | None = Query(default=None, max_length=255),
    commit_sha: str | None = Query(default=None, max_length=64),
    task_id: str | None = Query(default=None, max_length=128),
    agent_id: UUID | None = None,
    unacknowledged_only: bool = True,
    limit: int = Query(default=100, ge=1, le=200),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ImpactListResponse:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    effective_branch = branch or repo.default_branch
    branch_row = await resolve_branch(db, repo.id, effective_branch)
    effective_commit = commit_sha or (
        branch_row.last_indexed_commit_sha if branch_row else repo.last_indexed_commit
    )
    items = await list_impact_warnings(
        db,
        actor=actor,
        repository=repo,
        branch_name=effective_branch,
        commit_sha=effective_commit,
        task_id=task_id,
        agent_id=agent_id,
        unacknowledged_only=unacknowledged_only,
        limit=limit,
    )
    return ImpactListResponse(
        repository_id=repo.id,
        branch=effective_branch,
        commit_sha=effective_commit,
        items=[ImpactWarningResponse(**i) for i in items],
        total=len(items),
    )


@router.post("/{impact_id}/acknowledge", response_model=ImpactAcknowledgeResponse)
async def acknowledge_impact_warning_endpoint(
    impact_id: UUID,
    payload: ImpactAcknowledgeRequest | None = None,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ImpactAcknowledgeResponse:
    task_id = payload.task_id if payload is not None else None
    try:
        impact, ack = await acknowledge_impact(
            db, actor=actor, impact_id=impact_id, task_id=task_id
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Impact warning not found"
        ) from exc

    await record_audit(
        db,
        organization_id=impact.organization_id,
        actor=actor,
        action="impact.acknowledged",
        resource_type="impact_result",
        resource_id=str(impact.id),
        metadata={"repository_id": str(impact.repository_id), "task_id": task_id},
    )
    await db.commit()
    return ImpactAcknowledgeResponse(
        impact_id=impact.id,
        acknowledgement_id=ack.id,
        actor_user_id=ack.actor_user_id,
        actor_agent_id=ack.actor_agent_id,
        task_id=ack.task_id,
        acknowledged_at=ack.acknowledged_at,
    )
