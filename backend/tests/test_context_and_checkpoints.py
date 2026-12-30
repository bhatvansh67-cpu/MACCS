from pathlib import Path

from app.core.config import get_settings
from app.domain.indexing.service import index_repository_snapshot
from app.intelligence.snapshot import load_directory_snapshot
from app.models.identity import Repository
from app.models.ops import RetrievalEvent
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "sample_ts_repo"


async def test_context_secret_guard_verification_authority_and_fts_retrieval(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    _alice, org_a, sess_a = await create_user_with_org(
        db_session, username="ctx-alice", org_slug="ctx-org-a"
    )
    _bob, _org_b, sess_b = await create_user_with_org(
        db_session, username="ctx-bob", org_slug="ctx-org-b"
    )

    client.cookies.set(cookie_name, sess_a)
    repo_resp = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org_a.id),
            "provider_repo_id": "321",
            "owner": "ctx-org-a",
            "name": "sample-ts",
        },
    )
    repo_id = repo_resp.json()["id"]
    repo = (
        await db_session.execute(
            select(Repository).where(Repository.full_name == "ctx-org-a/sample-ts")
        )
    ).scalar_one()
    sha = "1" * 40
    await index_repository_snapshot(
        db_session,
        organization_id=org_a.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha=sha,
        bundle=load_directory_snapshot(FIXTURE_REPO),
    )

    # Create agent key for org_a
    agent = await client.post(
        "/api/v1/agents",
        json={"organization_id": str(org_a.id), "name": "agent-a"},
    )
    key_resp = await client.post(
        f"/api/v1/agents/{agent.json()['id']}/keys",
        json={
            "name": "ctx-key",
            "scopes": [
                "repo:read",
                "context:read",
                "context:write",
                "checkpoint:read",
                "checkpoint:write",
            ],
        },
    )
    agent_headers = {"Authorization": f"Bearer {key_resp.json()['api_key']}"}

    # Secret in context content is rejected with 422
    bad_ctx = await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "context_type": "implementation_fact",
            "title": "Bad secret",
            "content": "token=ghp_1234567890abcdefghij123456",
            "source_type": "agent",
            "source_reference": "session-1",
        },
        headers=agent_headers,
    )
    assert bad_ctx.status_code == 422

    # Agent requesting verified is downgraded to unverified (TRD §5.4)
    client.cookies.clear()
    created = await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "context_type": "interface",
            "title": "AuthService status contract",
            "content": "AuthService.getStatus returns authenticated or anonymous.",
            "source_type": "agent",
            "source_reference": "src/auth/service.ts",
            "verification_status": "verified",
            "related_files": ["src/auth/service.ts"],
            "related_symbols": ["AuthService"],
        },
        headers=agent_headers,
    )
    assert created.status_code == 201
    ctx_id = created.json()["id"]
    assert created.json()["verification_status"] == "unverified"
    assert len(created.json()["linked_entity_ids"]) >= 1

    # Agent CANNOT call /verify
    assert (
        await client.post(
            f"/api/v1/contexts/{ctx_id}/verify",
            json={"verification_status": "verified"},
            headers=agent_headers,
        )
    ).status_code == 403

    # Human user verifies record
    client.cookies.set(cookie_name, sess_a)
    verified = await client.post(
        f"/api/v1/contexts/{ctx_id}/verify",
        json={"verification_status": "verified"},
    )
    assert verified.status_code == 200
    assert verified.json()["verification_status"] == "verified"

    # Supersede creates linked new record without erasing history
    v2 = await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "context_type": "interface",
            "title": "AuthService status contract v2",
            "content": "AuthService.getStatus takes SessionUser | null.",
            "source_type": "developer",
            "source_reference": "review-note",
            "supersedes_id": ctx_id,
        },
    )
    assert v2.status_code == 201
    assert v2.json()["supersedes_id"] == ctx_id

    # Retrieve returns exact + FTS matches, token metadata, and writes retrieval_events
    retrieved = await client.post(
        "/api/v1/contexts/retrieve",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "task": "AuthService getStatus",
            "files": ["src/auth/service.ts"],
            "symbols": ["AuthService"],
        },
    )
    assert retrieved.status_code == 200
    body = retrieved.json()
    assert len(body["items"]) >= 1
    assert body["token_metadata"]["estimation_method"] == "approx_chars_4"
    assert body["token_metadata"]["estimated_tokens"] > 0
    assert body["repository_snapshot"]["index_watermark"] == sha
    ev_count = (
        await db_session.execute(select(func.count()).select_from(RetrievalEvent))
    ).scalar_one()
    assert ev_count == 1

    # Symbols, dependencies, and activity endpoints work
    syms = await client.get(f"/api/v1/repositories/{repo_id}/symbols?q=AuthService")
    assert syms.status_code == 200
    assert any(s["symbol_name"] == "AuthService" for s in syms.json())

    deps = await client.get(
        f"/api/v1/repositories/{repo_id}/dependencies?file_path=src/dashboard/StatusBanner.tsx"
    )
    assert deps.status_code == 200
    assert len(deps.json()["outgoing"]) >= 1

    # Bob (foreign tenant) is strictly isolated
    client.cookies.set(cookie_name, sess_b)
    assert (await client.get(f"/api/v1/contexts/{ctx_id}")).status_code == 404
    assert (await client.get(f"/api/v1/repositories/{repo_id}/symbols")).status_code == 404
    assert (await client.get(f"/api/v1/repositories/{repo_id}/activity")).status_code == 404


async def test_checkpoints_task_id_supersession_dirty_tree_and_secret_rejection(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    _alice, org_a, sess_a = await create_user_with_org(
        db_session, username="cp-alice", org_slug="cp-org-a"
    )
    client.cookies.set(cookie_name, sess_a)
    repo_resp = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org_a.id),
            "provider_repo_id": "654",
            "owner": "cp-org-a",
            "name": "app",
        },
    )
    repo_id = repo_resp.json()["id"]

    # Secret rejected with 422
    bad_cp = await client.post(
        "/api/v1/checkpoints",
        json={
            "repository_id": repo_id,
            "task_id": "task-1",
            "task_title": "Leaked",
            "task_objective": "AKIA1234567890ABCDEF",
        },
    )
    assert bad_cp.status_code == 422

    # Save v1 and v2 on same task_id -> v2 supersedes v1
    cp1 = await client.post(
        "/api/v1/checkpoints",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "commit_sha": "c" * 40,
            "task_id": "auth-feature",
            "task_title": "Auth refactor step 1",
            "task_objective": "Update login contract",
            "completed_work": ["Read service.ts"],
            "next_steps": ["Update StatusBanner.tsx"],
            "working_tree_dirty": False,
        },
    )
    assert cp1.status_code == 201

    cp2 = await client.post(
        "/api/v1/checkpoints",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "commit_sha": "c" * 40,
            "task_id": "auth-feature",
            "task_title": "Auth refactor step 2",
            "task_objective": "Update login contract",
            "working_tree_dirty": True,
            "next_steps": ["Run tests"],
        },
    )
    assert cp2.status_code == 201
    assert cp2.json()["supersedes_id"] == cp1.json()["id"]

    # Recover detects both commit drift and working_tree_dirty
    rec = await client.post(
        "/api/v1/checkpoints/recover",
        json={
            "repository_id": repo_id,
            "branch": "main",
            "task_id": "auth-feature",
            "current_commit_sha": "d" * 40,
        },
    )
    assert rec.status_code == 200
    body = rec.json()
    assert body["commit_drift"] is True
    assert body["needs_revalidation"] is True
    assert len(body["warnings"]) == 2
    assert body["checkpoint"]["task_title"] == "Auth refactor step 2"
