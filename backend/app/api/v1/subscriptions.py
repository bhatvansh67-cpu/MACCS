import asyncio
import secrets
from collections.abc import AsyncIterator
from datetime import datetime
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin, require_repo_access
from app.domain.events import event_hub, format_sse
from app.models.identity import Repository
from app.models.ops import AgentSubscription

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


class SubscriptionCreate(BaseModel):
    repository_id: UUID
    callback_url: str = Field(min_length=8, max_length=1024)
    secret: str | None = Field(default=None, min_length=16, max_length=255)
    event_types: list[str] = Field(default_factory=list)


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    repository_id: UUID
    agent_id: UUID | None
    callback_url: str
    event_types: list[str]
    active: bool
    created_at: datetime
    updated_at: datetime


class SubscriptionCreatedResponse(SubscriptionResponse):
    secret: str


def _validate_callback_url(url: str) -> None:
    parsed = urlparse(url)
    settings = get_settings()
    if settings.env == "production":
        if parsed.scheme != "https" or not parsed.netloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="callback_url must use https:// in production",
            )
    elif parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="callback_url must use http:// or https://",
        )


async def _load_repo(db: AsyncSession, actor: ActorContext, repository_id: UUID) -> Repository:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    return repo


@router.post("", response_model=SubscriptionCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_subscription(
    payload: SubscriptionCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> SubscriptionCreatedResponse:
    repo = await _load_repo(db, actor, payload.repository_id)
    if actor.kind == "user":
        require_org_admin(actor, repo.organization_id)
    else:
        require_repo_access(actor, repo.organization_id, repo.id, required_scope="context:read")
    _validate_callback_url(payload.callback_url)

    signing_secret = payload.secret or secrets.token_urlsafe(24)
    sub = AgentSubscription(
        organization_id=repo.organization_id,
        repository_id=repo.id,
        agent_id=actor.agent_id if actor.kind == "agent" else None,
        callback_url=payload.callback_url,
        secret=signing_secret,
        event_types=list(payload.event_types),
        active=True,
    )
    db.add(sub)
    await db.flush()
    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="subscription.created",
        resource_type="agent_subscription",
        resource_id=str(sub.id),
        metadata={"repository_id": str(repo.id), "event_types": sub.event_types},
    )
    await db.commit()
    await db.refresh(sub)
    return SubscriptionCreatedResponse.model_validate(sub)


@router.get("", response_model=list[SubscriptionResponse])
async def list_subscriptions(
    repository_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[SubscriptionResponse]:
    repo = await _load_repo(db, actor, repository_id)
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="context:read")
    stmt = select(AgentSubscription).where(
        AgentSubscription.organization_id == repo.organization_id,
        AgentSubscription.repository_id == repo.id,
    )
    if actor.kind == "agent":
        stmt = stmt.where(AgentSubscription.agent_id == actor.agent_id)
    rows = (await db.execute(stmt.order_by(AgentSubscription.created_at.desc()))).scalars().all()
    return [SubscriptionResponse.model_validate(r) for r in rows]


@router.get("/stream")
async def stream_repository_events(
    repository_id: UUID,
    once: bool = Query(default=False),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> StreamingResponse:
    repo = await _load_repo(db, actor, repository_id)
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="context:read")
    org_id = repo.organization_id
    r_id = repo.id

    async def _event_gen() -> AsyncIterator[str]:
        if once:
            recent = event_hub.recent_events(org_id, r_id)
            if recent:
                for ev in recent:
                    yield format_sse(ev["event_type"], ev)
                return
            with event_hub.subscribe(org_id, r_id) as queue:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=0.05)
                    yield format_sse(ev["event_type"], ev)
                except TimeoutError:
                    yield format_sse("keepalive", {"repository_id": str(r_id), "status": "ok"})
            return

        yield ": connected\n\n"
        with event_hub.subscribe(org_id, r_id) as queue:
            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield format_sse(ev["event_type"], ev)
                except TimeoutError:
                    yield ": keepalive\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(
    subscription_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    sub = (
        await db.execute(select(AgentSubscription).where(AgentSubscription.id == subscription_id))
    ).scalar_one_or_none()
    if sub is None or sub.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if actor.kind == "agent":
        if sub.agent_id != actor.agent_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found"
            )
    else:
        require_org_admin(actor, sub.organization_id)
    await db.delete(sub)
    await record_audit(
        db,
        organization_id=sub.organization_id,
        actor=actor,
        action="subscription.deleted",
        resource_type="agent_subscription",
        resource_id=str(sub.id),
    )
    await db.commit()
