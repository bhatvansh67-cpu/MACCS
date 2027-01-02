from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ActorContext
from app.core.security import (
    generate_session_token,
    hash_token,
    sign_oauth_state,
    verify_oauth_state,
)
from app.models.enums import MemberRole
from app.models.identity import (
    Organization,
    OrganizationMember,
    User,
    UserSession,
)
from app.schemas.auth import (
    ActorResponse,
    AuthProvidersResponse,
    LogoutResponse,
    OrgMembershipSummary,
)
from app.scripts.seed_dev import seed_database

router = APIRouter(prefix="/auth", tags=["auth"])


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def _exchange_github_code(code: str) -> str:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{settings.github_oauth_base_url}/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_uri,
            },
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="GitHub OAuth token exchange failed"
        )
    token = resp.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="GitHub did not return an access token"
        )
    return token


async def _fetch_github_profile(access_token: str) -> dict[str, object]:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{settings.github_api_base_url}/user",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to fetch GitHub profile"
        )
    data = resp.json()
    if not isinstance(data, dict) or "id" not in data or "login" not in data:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid GitHub profile payload"
        )
    return data


async def _user_actor_response(db: AsyncSession, user: User) -> ActorResponse:
    memberships = (
        await db.execute(
            select(Organization, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user.id, Organization.deleted_at.is_(None))
        )
    ).all()
    return ActorResponse(
        kind="user",
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        organizations=[
            OrgMembershipSummary(organization_id=org.id, name=org.name, slug=org.slug, role=role)
            for org, role in memberships
        ],
    )


@router.get("/providers", response_model=AuthProvidersResponse)
async def get_auth_providers() -> AuthProvidersResponse:
    settings = get_settings()
    return AuthProvidersResponse(
        github_oauth_enabled=bool(settings.github_client_id and settings.github_client_secret),
        dev_login_enabled=(settings.env != "production" and settings.maccs_dev_seed),
    )


@router.post("/dev-login", response_model=ActorResponse)
async def dev_login(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ActorResponse:
    settings = get_settings()
    if settings.env == "production" or not settings.maccs_dev_seed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dev login requires ENV!=production and MACCS_DEV_SEED=true",
        )
    await seed_database(db)
    user = (
        await db.execute(
            select(User).where(User.username == "dev-owner", User.deleted_at.is_(None))
        )
    ).scalar_one()
    raw_session, token_hash = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=_utcnow() + timedelta(seconds=settings.session_ttl_seconds),
            user_agent=request.headers.get("User-Agent", "")[:500] or None,
        )
    )
    await db.commit()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
        path="/",
    )
    return await _user_actor_response(db, user)


@router.get("/github")
async def github_oauth_start() -> RedirectResponse:
    settings = get_settings()
    if not settings.github_client_id or not settings.github_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth is not configured",
        )
    state = sign_oauth_state(settings.session_secret, {"nonce": token_urlsafe(16)})
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": settings.github_oauth_redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
    )
    return RedirectResponse(
        url=f"{settings.github_oauth_base_url}/login/oauth/authorize?{params}",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/github/callback")
async def github_oauth_callback(
    request: Request,
    code: str = Query(min_length=1),
    state: str = Query(min_length=1),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RedirectResponse:
    settings = get_settings()
    if not settings.github_client_id or not settings.github_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth is not configured",
        )
    if verify_oauth_state(settings.session_secret, state) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state")

    access_token = await _exchange_github_code(code)
    profile = await _fetch_github_profile(access_token)
    github_id = int(str(profile["id"]))
    login = str(profile["login"])
    email = str(profile["email"]) if profile.get("email") else None
    display_name = str(profile["name"]) if profile.get("name") else login
    avatar_url = str(profile["avatar_url"]) if profile.get("avatar_url") else None

    # Never persist the GitHub OAuth access_token in shared DB or cookies.
    user = (
        await db.execute(select(User).where(User.github_user_id == github_id))
    ).scalar_one_or_none()
    if user is None:
        user = User(
            github_user_id=github_id,
            username=login,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url,
        )
        db.add(user)
        await db.flush()

        # Provision a personal default workspace on first login.
        slug_base = login.lower().replace("_", "-")
        existing_slug = (
            await db.execute(select(Organization).where(Organization.slug == slug_base))
        ).scalar_one_or_none()
        slug = slug_base if existing_slug is None else f"{slug_base}-{github_id}"
        org = Organization(name=f"{display_name} Workspace", slug=slug)
        db.add(org)
        await db.flush()
        db.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=user.id,
                role=MemberRole.OWNER,
            )
        )
    else:
        user.username = login
        user.email = email
        user.display_name = display_name
        user.avatar_url = avatar_url

    raw_session, token_hash = generate_session_token()
    expires_at = _utcnow() + timedelta(seconds=settings.session_ttl_seconds)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=request.headers.get("User-Agent", "")[:500] or None,
        )
    )
    await db.commit()

    redirect = RedirectResponse(url=settings.frontend_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_seconds,
        path="/",
    )
    return redirect


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> LogoutResponse:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.session_cookie_name)
    if raw_cookie:
        session = (
            await db.execute(
                select(UserSession).where(UserSession.token_hash == hash_token(raw_cookie))
            )
        ).scalar_one_or_none()
        if session is not None and session.revoked_at is None:
            session.revoked_at = _utcnow()
            await db.commit()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return LogoutResponse(logged_out=True)


@router.get("/me", response_model=ActorResponse)
async def get_me(
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ActorResponse:
    if actor.kind == "agent":
        org_ids = actor.member_org_ids()
        orgs = (
            (
                await db.execute(
                    select(Organization).where(
                        Organization.id.in_(org_ids), Organization.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        return ActorResponse(
            kind="agent",
            agent_id=actor.agent_id,
            organizations=[
                OrgMembershipSummary(
                    organization_id=o.id, name=o.name, slug=o.slug, role=MemberRole.MEMBER
                )
                for o in orgs
            ],
            scopes=sorted(actor.scopes),
        )

    assert actor.user_id is not None
    user = (await db.execute(select(User).where(User.id == actor.user_id))).scalar_one()
    return await _user_actor_response(db, user)
