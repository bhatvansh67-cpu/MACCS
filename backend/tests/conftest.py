import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure tests never depend on a developer's local .env file.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("SESSION_SECRET", "test-session-secret-key-at-least-32-chars")
os.environ.setdefault("GITHUB_CLIENT_ID", "test-gh-client-id")
os.environ.setdefault("GITHUB_CLIENT_SECRET", "test-gh-client-secret")

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import generate_session_token
from app.main import create_app
from app.models import Base
from app.models.enums import MemberRole
from app.models.identity import Organization, OrganizationMember, User, UserSession


@pytest.fixture()
async def db_session(tmp_path: Path) -> AsyncIterator[AsyncSession]:
    # Uses TEST_DATABASE_URL (real PostgreSQL in CI) or isolated SQLite file locally.
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    engine = create_async_engine(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture()
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    get_settings.cache_clear()
    app = create_app()

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def create_user_with_org(
    db: AsyncSession, *, username: str, org_slug: str, role: MemberRole = MemberRole.OWNER
) -> tuple[User, Organization, str]:
    user = User(username=username, display_name=username)
    org = Organization(name=f"{org_slug} Org", slug=org_slug)
    db.add_all([user, org])
    await db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=role))
    raw_session, token_hash = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    await db.commit()
    return user, org, raw_session


def auth_cookie(raw_session: str) -> dict[str, str]:
    return {get_settings().session_cookie_name: raw_session}


def parse_uuid(value: str) -> UUID:
    return UUID(value)
