"""Explicit opt-in dev seed CLI. Hard-refuses execution when ENV=production."""

import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import dispose_engine, get_session_factory
from app.core.security import generate_agent_api_key
from app.models.enums import MemberRole
from app.models.identity import (
    Agent,
    ApiCredential,
    Organization,
    OrganizationMember,
    Repository,
    User,
)


def assert_seed_allowed(settings: Settings) -> None:
    if settings.env == "production":
        raise RuntimeError("Dev seed is strictly forbidden when ENV=production")
    if not settings.maccs_dev_seed:
        raise RuntimeError("Set MACCS_DEV_SEED=true to run the dev seed script")


async def seed_database(db: AsyncSession) -> str | None:
    org = (
        await db.execute(select(Organization).where(Organization.slug == "maccs-dev"))
    ).scalar_one_or_none()
    if org is not None:
        return None

    user = User(username="dev-owner", display_name="Dev Owner", email="dev@example.local")
    org = Organization(name="MACCS Dev Workspace", slug="maccs-dev")
    db.add_all([user, org])
    await db.flush()

    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role=MemberRole.OWNER))
    db.add(
        Repository(
            organization_id=org.id,
            provider="github",
            provider_repo_id="dev-0001",
            owner="maccs-dev",
            name="sample-ts-app",
            full_name="maccs-dev/sample-ts-app",
            default_branch="main",
            visibility="private",
            index_status="pending",
            index_coverage={},
        )
    )
    agent = Agent(
        organization_id=org.id,
        created_by_user_id=user.id,
        name="dev-mcp-agent",
        client_type="mcp",
        description="Local development seed agent",
    )
    db.add(agent)
    await db.flush()

    plaintext, prefix, key_hash = generate_agent_api_key()
    db.add(
        ApiCredential(
            organization_id=org.id,
            agent_id=agent.id,
            name="dev-seed-key",
            key_prefix=prefix,
            key_hash=key_hash,
            scopes=["*"],
        )
    )
    await db.commit()
    return plaintext


async def _main() -> int:
    settings = get_settings()
    assert_seed_allowed(settings)
    factory = get_session_factory()
    async with factory() as session:
        key = await seed_database(session)
    await dispose_engine()
    if key is None:
        print("Dev seed already present; nothing created.")
    else:
        print("Dev seed created. Save this agent API key (shown once):")
        print(key)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
