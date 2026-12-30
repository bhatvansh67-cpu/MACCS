"""FastAPI dependencies for authentication, authorization, and audit logging."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import request_id_var
from app.core.permissions import ActorContext
from app.core.security import hash_token, parse_agent_api_key_prefix, verify_token_hash
from app.models.enums import MemberRole
from app.models.identity import (
    Agent,
    ApiCredential,
    AuditEvent,
    OrganizationMember,
    User,
    UserSession,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _is_expired(dt: datetime | None, now: datetime) -> bool:
    if dt is None:
        return False
    # SQLite returns naive datetimes; normalize to UTC for comparison.
    cmp = dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return cmp <= now


async def _actor_from_api_key(db: AsyncSession, raw_key: str) -> ActorContext:
    prefix = parse_agent_api_key_prefix(raw_key)
    if not prefix:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")

    stmt = select(ApiCredential).where(ApiCredential.key_prefix == prefix)
    cred = (await db.execute(stmt)).scalar_one_or_none()
    now = _utcnow()
    if (
        cred is None
        or cred.revoked_at is not None
        or _is_expired(cred.expires_at, now)
        or not verify_token_hash(raw_key, cred.key_hash)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")

    agent = (
        await db.execute(
            select(Agent).where(
                Agent.id == cred.agent_id,
                Agent.deleted_at.is_(None),
                Agent.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Agent inactive")

    cred.last_used_at = now
    await db.commit()

    allowed_repos = (
        frozenset(UUID(str(r)) for r in cred.allowed_repository_ids)
        if cred.allowed_repository_ids is not None
        else None
    )
    return ActorContext(
        kind="agent",
        agent_id=agent.id,
        api_credential_id=cred.id,
        org_roles={agent.organization_id: MemberRole.MEMBER},
        allowed_repository_ids=allowed_repos,
        scopes=frozenset(str(s) for s in cred.scopes),
    )


async def _actor_from_session_cookie(db: AsyncSession, raw_token: str) -> ActorContext:
    token_hash = hash_token(raw_token)
    session = (
        await db.execute(select(UserSession).where(UserSession.token_hash == token_hash))
    ).scalar_one_or_none()
    now = _utcnow()
    if session is None or session.revoked_at is not None or _is_expired(session.expires_at, now):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")

    user = (
        await db.execute(
            select(User).where(
                User.id == session.user_id,
                User.deleted_at.is_(None),
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    memberships = (
        (await db.execute(select(OrganizationMember).where(OrganizationMember.user_id == user.id)))
        .scalars()
        .all()
    )
    org_roles = {m.organization_id: m.role for m in memberships}
    return ActorContext(kind="user", user_id=user.id, org_roles=org_roles)


async def get_current_actor(
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ActorContext:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return await _actor_from_api_key(db, auth_header.removeprefix("Bearer ").strip())

    settings = get_settings()
    raw_cookie = request.cookies.get(settings.session_cookie_name)
    if raw_cookie:
        return await _actor_from_session_cookie(db, raw_cookie)

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


async def record_audit(
    db: AsyncSession,
    *,
    organization_id: UUID,
    actor: ActorContext,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            organization_id=organization_id,
            actor_type=actor.kind,
            actor_id=actor.user_id if actor.kind == "user" else actor.agent_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata or {},
            request_id=request_id_var.get(),
            created_at=_utcnow(),
        )
    )
