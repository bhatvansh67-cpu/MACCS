from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from app.core.config import get_settings
from app.models.context import Checkpoint, ContextConflict, ContextRecord
from app.models.graph import CodeEntity
from app.models.identity import Repository
from app.workers.main import process_one_job
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def test_dev_login_disabled_by_default_and_refused_in_production(
    client: AsyncClient,
) -> None:
    prov = await client.get("/api/v1/auth/providers")
    assert prov.status_code == 200
    assert prov.json()["dev_login_enabled"] is False

    denied = await client.post("/api/v1/auth/dev-login")
    assert denied.status_code == 403

    with patch.dict(
        "os.environ",
        {
            "ENV": "production",
            "MACCS_DEV_SEED": "false",
            "COOKIE_SECURE": "true",
            "SESSION_SECRET": "p" * 40,
        },
    ):
        get_settings.cache_clear()
        try:
            prod_denied = await client.post("/api/v1/auth/dev-login")
            assert prod_denied.status_code == 403
        finally:
            get_settings.cache_clear()


async def test_dev_login_auto_seeds_demo_repo_context_conflict_and_checkpoint(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    with patch.dict("os.environ", {"ENV": "development", "MACCS_DEV_SEED": "true"}):
        get_settings.cache_clear()
        try:
            prov = await client.get("/api/v1/auth/providers")
            assert prov.status_code == 200
            assert prov.json()["dev_login_enabled"] is True

            resp = await client.post("/api/v1/auth/dev-login")
            assert resp.status_code == 200
            assert resp.json()["username"] == "dev-owner"
            assert get_settings().session_cookie_name in resp.cookies

            # /me works immediately and demo repo + AST + contexts + conflict + checkpoint exist.
            me = await client.get("/api/v1/auth/me")
            assert me.status_code == 200

            repos = (await client.get("/api/v1/repositories")).json()["items"]
            assert len(repos) == 1
            assert repos[0]["full_name"] == "maccs-dev/sample-ts-app"
            assert repos[0]["index_status"] == "indexed"

            entities = (await db_session.execute(select(CodeEntity))).scalars().all()
            contexts = (await db_session.execute(select(ContextRecord))).scalars().all()
            conflicts = (await db_session.execute(select(ContextConflict))).scalars().all()
            checkpoints = (await db_session.execute(select(Checkpoint))).scalars().all()
            assert len(entities) > 0
            assert len(contexts) == 2
            assert len(conflicts) == 1
            assert len(checkpoints) == 1 and checkpoints[0].working_tree_dirty is True
        finally:
            get_settings.cache_clear()


async def test_local_repo_indexing_works_in_development_and_blocks_traversal_and_prod(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path
) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "hello.ts").write_text("export function greet(n: string): string { return n; }\n")

    cookie_name = get_settings().session_cookie_name
    _u, org, sess = await create_user_with_org(db_session, username="loc-u", org_slug="loc-org")
    org_id = str(org.id)
    client.cookies.set(cookie_name, sess)

    reg = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": org_id,
            "provider_repo_id": "loc-1",
            "owner": "loc-org",
            "name": "local-app",
            "clone_url": f"local://{tmp_path.as_posix()}",
        },
    )
    assert reg.status_code == 201
    repo_id = reg.json()["id"]

    # Enqueue manual job (use test env to prevent detached BackgroundTasks session on sqlite).
    trig = await client.post(f"/api/v1/repositories/{repo_id}/index", json={})
    assert trig.status_code == 202

    with patch.dict("os.environ", {"ENV": "development"}):
        get_settings.cache_clear()
        try:
            assert await process_one_job(db_session) is True
        finally:
            get_settings.cache_clear()

    repo_row = (
        await db_session.execute(select(Repository).where(Repository.id == UUID(repo_id)))
    ).scalar_one()
    assert repo_row.index_status == "indexed"

    # Rejects path traversal and non-development ENV
    bad_repo = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": org_id,
            "provider_repo_id": "loc-2",
            "owner": "loc-org",
            "name": "evil-app",
            "clone_url": "local://../etc",
        },
    )
    bad_id = bad_repo.json()["id"]
    await client.post(f"/api/v1/repositories/{bad_id}/index", json={})
    with patch.dict("os.environ", {"ENV": "development"}):
        get_settings.cache_clear()
        try:
            assert await process_one_job(db_session) is True
        finally:
            get_settings.cache_clear()
    jobs = (await client.get(f"/api/v1/repositories/{bad_id}/jobs")).json()
    assert jobs[0]["status"] == "dead_letter"
    assert jobs[0]["error_category"] == "snapshot_limit"

    # Production refuses local:// even for valid existing directories
    prod_repo = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": org_id,
            "provider_repo_id": "loc-3",
            "owner": "loc-org",
            "name": "prod-blocked",
            "clone_url": f"local://{tmp_path.as_posix()}",
        },
    )
    prod_id = prod_repo.json()["id"]
    await client.post(f"/api/v1/repositories/{prod_id}/index", json={})
    with patch.dict(
        "os.environ",
        {
            "ENV": "production",
            "COOKIE_SECURE": "true",
            "SESSION_SECRET": "p" * 40,
        },
    ):
        get_settings.cache_clear()
        try:
            assert await process_one_job(db_session) is True
        finally:
            get_settings.cache_clear()
    prod_jobs = (await client.get(f"/api/v1/repositories/{prod_id}/jobs")).json()
    assert prod_jobs[0]["status"] == "dead_letter"
    assert prod_jobs[0]["error_category"] == "github_error"
