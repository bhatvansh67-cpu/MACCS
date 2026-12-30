from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin, require_org_member
from app.core.security import generate_agent_api_key
from app.models.identity import Agent, ApiCredential, Repository
from app.schemas.agents import (
    AgentCreate,
    AgentResponse,
    ApiKeyCreate,
    ApiKeyIssuedResponse,
    ApiKeyResponse,
)
from app.schemas.common import Page

router = APIRouter(prefix="/agents", tags=["agents"])


async def _validate_repo_ids_belong_to_org(
    db: AsyncSession, organization_id: UUID, repo_ids: list[UUID] | None
) -> list[str] | None:
    if repo_ids is None:
        return None
    if not repo_ids:
        return []
    found = set(
        (
            await db.execute(
                select(Repository.id).where(
                    Repository.id.in_(repo_ids),
                    Repository.organization_id == organization_id,
                    Repository.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if found != set(repo_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more allowed_repository_ids do not belong to this organization",
        )
    return [str(r) for r in repo_ids]


async def _get_org_agent(db: AsyncSession, actor: ActorContext, agent_id: UUID) -> Agent:
    agent = (
        await db.execute(select(Agent).where(Agent.id == agent_id, Agent.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if agent is None or agent.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return agent


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def register_agent(
    payload: AgentCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AgentResponse:
    require_org_admin(actor, payload.organization_id)
    agent = Agent(
        organization_id=payload.organization_id,
        created_by_user_id=actor.user_id,
        name=payload.name,
        client_type=payload.client_type,
        description=payload.description,
    )
    db.add(agent)
    await db.flush()
    await record_audit(
        db,
        organization_id=agent.organization_id,
        actor=actor,
        action="agent.registered",
        resource_type="agent",
        resource_id=str(agent.id),
        metadata={"name": agent.name, "client_type": agent.client_type},
    )
    await db.commit()
    await db.refresh(agent)
    return AgentResponse.model_validate(agent)


@router.get("", response_model=Page[AgentResponse])
async def list_agents(
    organization_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Page[AgentResponse]:
    org_ids = actor.member_org_ids()
    if organization_id is not None:
        require_org_member(actor, organization_id)
        org_ids = frozenset({organization_id})
    if not org_ids:
        return Page(items=[], total=0, limit=limit, offset=offset)

    base = select(Agent).where(Agent.organization_id.in_(org_ids), Agent.deleted_at.is_(None))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        (await db.execute(base.order_by(Agent.created_at.desc()).limit(limit).offset(offset)))
        .scalars()
        .all()
    )
    return Page(
        items=[AgentResponse.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_agent(
    agent_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    agent = await _get_org_agent(db, actor, agent_id)
    require_org_admin(actor, agent.organization_id)
    now = datetime.now(UTC)
    agent.is_active = False
    agent.deleted_at = now
    creds = (
        (
            await db.execute(
                select(ApiCredential).where(
                    ApiCredential.agent_id == agent.id, ApiCredential.revoked_at.is_(None)
                )
            )
        )
        .scalars()
        .all()
    )
    for cred in creds:
        cred.revoked_at = now
    await record_audit(
        db,
        organization_id=agent.organization_id,
        actor=actor,
        action="agent.revoked",
        resource_type="agent",
        resource_id=str(agent.id),
    )
    await db.commit()


@router.post(
    "/{agent_id}/keys",
    response_model=ApiKeyIssuedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_key(
    agent_id: UUID,
    payload: ApiKeyCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ApiKeyIssuedResponse:
    agent = await _get_org_agent(db, actor, agent_id)
    require_org_admin(actor, agent.organization_id)
    allowed = await _validate_repo_ids_belong_to_org(
        db, agent.organization_id, payload.allowed_repository_ids
    )
    plaintext, prefix, key_hash = generate_agent_api_key()
    cred = ApiCredential(
        organization_id=agent.organization_id,
        agent_id=agent.id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        allowed_repository_ids=allowed,
        expires_at=payload.expires_at,
    )
    db.add(cred)
    await db.flush()
    await record_audit(
        db,
        organization_id=agent.organization_id,
        actor=actor,
        action="agent_key.issued",
        resource_type="api_credential",
        resource_id=str(cred.id),
        metadata={"agent_id": str(agent.id), "key_prefix": prefix},
    )
    await db.commit()
    await db.refresh(cred)
    base = ApiKeyResponse.model_validate(cred)
    return ApiKeyIssuedResponse(**base.model_dump(), api_key=plaintext)


@router.get("/{agent_id}/keys", response_model=list[ApiKeyResponse])
async def list_agent_keys(
    agent_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[ApiKeyResponse]:
    agent = await _get_org_agent(db, actor, agent_id)
    require_org_admin(actor, agent.organization_id)
    rows = (
        (
            await db.execute(
                select(ApiCredential)
                .where(ApiCredential.agent_id == agent.id)
                .order_by(ApiCredential.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [ApiKeyResponse.model_validate(r) for r in rows]


@router.post("/{agent_id}/keys/{key_id}/rotate", response_model=ApiKeyIssuedResponse)
async def rotate_agent_key(
    agent_id: UUID,
    key_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ApiKeyIssuedResponse:
    agent = await _get_org_agent(db, actor, agent_id)
    require_org_admin(actor, agent.organization_id)
    old = (
        await db.execute(
            select(ApiCredential).where(
                ApiCredential.id == key_id,
                ApiCredential.agent_id == agent.id,
                ApiCredential.organization_id == agent.organization_id,
            )
        )
    ).scalar_one_or_none()
    if old is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    old.revoked_at = datetime.now(UTC)

    plaintext, prefix, key_hash = generate_agent_api_key()
    new_cred = ApiCredential(
        organization_id=agent.organization_id,
        agent_id=agent.id,
        name=old.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=list(old.scopes),
        allowed_repository_ids=list(old.allowed_repository_ids)
        if old.allowed_repository_ids is not None
        else None,
        expires_at=old.expires_at,
    )
    db.add(new_cred)
    await db.flush()
    await record_audit(
        db,
        organization_id=agent.organization_id,
        actor=actor,
        action="agent_key.rotated",
        resource_type="api_credential",
        resource_id=str(new_cred.id),
        metadata={"replaced_key_id": str(old.id), "key_prefix": prefix},
    )
    await db.commit()
    await db.refresh(new_cred)
    base = ApiKeyResponse.model_validate(new_cred)
    return ApiKeyIssuedResponse(**base.model_dump(), api_key=plaintext)


@router.delete("/{agent_id}/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_agent_key(
    agent_id: UUID,
    key_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    agent = await _get_org_agent(db, actor, agent_id)
    require_org_admin(actor, agent.organization_id)
    cred = (
        await db.execute(
            select(ApiCredential).where(
                ApiCredential.id == key_id,
                ApiCredential.agent_id == agent.id,
                ApiCredential.organization_id == agent.organization_id,
            )
        )
    ).scalar_one_or_none()
    if cred is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    cred.revoked_at = datetime.now(UTC)
    await record_audit(
        db,
        organization_id=agent.organization_id,
        actor=actor,
        action="agent_key.revoked",
        resource_type="api_credential",
        resource_id=str(cred.id),
    )
    await db.commit()
