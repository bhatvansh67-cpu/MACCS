"""Explicit opt-in dev seed CLI & auto-seed helper. Hard-refuses when ENV=production."""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import dispose_engine, get_session_factory
from app.core.permissions import ActorContext
from app.core.security import generate_agent_api_key
from app.domain.checkpoints.service import save_checkpoint
from app.domain.context.service import create_context_conflict, create_context_record
from app.domain.indexing.service import index_repository_snapshot
from app.intelligence.snapshot import load_directory_snapshot
from app.models.enums import ContextType, MemberRole, SourceType, VerificationStatus
from app.models.identity import (
    Agent,
    ApiCredential,
    Organization,
    OrganizationMember,
    Repository,
    User,
)

_FIXTURE_REPO = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "sample_ts_repo"
_DEV_COMMIT_SHA = "dev0000000000000000000000000000000000001"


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
    has_fixture = _FIXTURE_REPO.is_dir()
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="dev-0001",
        owner="maccs-dev",
        name="sample-ts-app",
        full_name="maccs-dev/sample-ts-app",
        clone_url=f"local://{_FIXTURE_REPO.as_posix()}" if has_fixture else None,
        default_branch="main",
        visibility="private",
        index_status="pending",
        index_coverage={},
    )
    db.add(repo)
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

    if has_fixture:
        await index_repository_snapshot(
            db,
            organization_id=org.id,
            repository_id=repo.id,
            branch_name="main",
            commit_sha=_DEV_COMMIT_SHA,
            bundle=load_directory_snapshot(_FIXTURE_REPO),
            commit_message="Initial local dev seed snapshot",
        )
        actor = ActorContext(kind="user", user_id=user.id, org_roles={org.id: MemberRole.OWNER})
        rec_a, _ = await create_context_record(
            db,
            actor=actor,
            repository=repo,
            branch_name="main",
            context_type=ContextType.INTERFACE,
            title="AuthService session contract",
            content="AuthService.getStatus accepts SessionUser | null and returns AuthState.",
            structured_payload={},
            source_type=SourceType.DEVELOPER,
            source_reference="src/auth/service.ts",
            requested_status=VerificationStatus.VERIFIED,
            related_files=["src/auth/service.ts"],
            related_symbols=["AuthService"],
        )
        rec_b, _ = await create_context_record(
            db,
            actor=actor,
            repository=repo,
            branch_name="main",
            context_type=ContextType.ARCHITECTURE_DECISION,
            title="AuthService null-user fallback",
            content="Should AuthService.getStatus throw or return 'anonymous' on null user?",
            structured_payload={},
            source_type=SourceType.DEVELOPER,
            source_reference="review-note-1",
            requested_status=VerificationStatus.PROPOSED,
            related_files=["src/auth/service.ts"],
        )
        await create_context_conflict(
            db,
            actor=actor,
            repository=repo,
            record_a_id=rec_a.id,
            record_b_id=rec_b.id,
            reason="Two notes disagree on null-user handling in AuthService.getStatus.",
        )
        await save_checkpoint(
            db,
            actor=actor,
            repository=repo,
            branch_name="main",
            commit_sha=_DEV_COMMIT_SHA,
            task_id="dev-onboarding-task",
            task_title="Wire StatusBanner to AuthService",
            task_objective="Verify AuthService exports and StatusBanner formatting.",
            working_tree_dirty=True,
            completed_work=["Indexed sample_ts_repo"],
            modified_files=["src/dashboard/StatusBanner.tsx"],
            modified_symbols=["StatusBanner"],
            next_steps=["Review open conflict in AuthService"],
        )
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
