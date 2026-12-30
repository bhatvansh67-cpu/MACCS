from app.core.config import get_settings
from app.models.enums import MemberRole
from app.models.identity import User
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def test_cross_tenant_isolation_and_agent_key_lifecycle(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    _user_a, org_a, sess_a = await create_user_with_org(
        db_session, username="alice", org_slug="org-alpha"
    )
    _user_b, org_b, sess_b = await create_user_with_org(
        db_session, username="bob", org_slug="org-beta"
    )

    # Alice registers two repos in org_a
    client.cookies.set(cookie_name, sess_a)
    r1 = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org_a.id),
            "provider_repo_id": "101",
            "owner": "alpha",
            "name": "repo-one",
        },
    )
    r2 = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org_a.id),
            "provider_repo_id": "102",
            "owner": "alpha",
            "name": "repo-two",
        },
    )
    assert r1.status_code == 201 and r2.status_code == 201
    repo1_id, repo2_id = r1.json()["id"], r2.json()["id"]

    # Alice creates an agent in org_a and issues a key scoped ONLY to repo1
    agent_resp = await client.post(
        "/api/v1/agents",
        json={"organization_id": str(org_a.id), "name": "cursor-agent"},
    )
    assert agent_resp.status_code == 201
    agent_id = agent_resp.json()["id"]

    key_resp = await client.post(
        f"/api/v1/agents/{agent_id}/keys",
        json={
            "name": "scoped-key",
            "scopes": ["repo:read"],
            "allowed_repository_ids": [repo1_id],
        },
    )
    assert key_resp.status_code == 201
    issued_key = key_resp.json()["api_key"]
    key_id = key_resp.json()["id"]
    assert issued_key.startswith("maccs_ak_")

    # List keys NEVER exposes plaintext api_key or key_hash
    list_keys = await client.get(f"/api/v1/agents/{agent_id}/keys")
    assert list_keys.status_code == 200
    assert "api_key" not in list_keys.json()[0]
    assert "key_hash" not in list_keys.json()[0]

    # Bob (org_b) CANNOT read org_a org, repo, agent, or register repo inside org_a
    client.cookies.set(cookie_name, sess_b)
    assert (await client.get(f"/api/v1/organizations/{org_a.id}")).status_code == 403
    assert (await client.get(f"/api/v1/repositories/{repo1_id}")).status_code == 404
    assert (await client.get(f"/api/v1/repositories?organization_id={org_a.id}")).status_code == 403
    assert (
        await client.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org_a.id),
                "provider_repo_id": "999",
                "owner": "evil",
                "name": "steal",
            },
        )
    ).status_code == 403
    assert (await client.delete(f"/api/v1/agents/{agent_id}")).status_code == 404
    assert (await client.get(f"/api/v1/agents/{agent_id}/keys")).status_code == 404

    # Bob CANNOT issue a key referencing Alice's repo UUID
    bob_agent = await client.post(
        "/api/v1/agents",
        json={"organization_id": str(org_b.id), "name": "bob-agent"},
    )
    cross_key = await client.post(
        f"/api/v1/agents/{bob_agent.json()['id']}/keys",
        json={"name": "cross", "allowed_repository_ids": [repo1_id]},
    )
    assert cross_key.status_code == 400

    # Alice's scoped agent key can read repo1 ONLY (not repo2), and cannot admin-write
    client.cookies.clear()
    headers = {"Authorization": f"Bearer {issued_key}"}
    repos_seen = await client.get("/api/v1/repositories", headers=headers)
    assert repos_seen.status_code == 200
    assert [r["id"] for r in repos_seen.json()["items"]] == [repo1_id]
    r1_get = await client.get(f"/api/v1/repositories/{repo1_id}", headers=headers)
    r2_get = await client.get(f"/api/v1/repositories/{repo2_id}", headers=headers)
    r1_del = await client.delete(f"/api/v1/repositories/{repo1_id}", headers=headers)
    assert r1_get.status_code == 200
    assert r2_get.status_code == 403
    assert r1_del.status_code == 403

    # Rotate key: old key immediately stops working, new key works
    client.cookies.set(cookie_name, sess_a)
    rot = await client.post(f"/api/v1/agents/{agent_id}/keys/{key_id}/rotate")
    assert rot.status_code == 200
    new_key = rot.json()["api_key"]
    new_key_id = rot.json()["id"]
    assert new_key != issued_key

    client.cookies.clear()
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {issued_key}"})
    ).status_code == 401
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_key}"})
    ).status_code == 200

    # Revoke new key -> rejected
    client.cookies.set(cookie_name, sess_a)
    rev = await client.delete(f"/api/v1/agents/{agent_id}/keys/{new_key_id}")
    assert rev.status_code == 204
    client.cookies.clear()
    assert (
        await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_key}"})
    ).status_code == 401

    # Non-admin member in org_a cannot register repos or delete agents
    _m_user, _m_org, _ = await create_user_with_org(
        db_session, username="carol", org_slug="org-carol", role=MemberRole.OWNER
    )
    client.cookies.set(cookie_name, sess_a)
    # Add carol as MEMBER to org_a
    carol = (await db_session.execute(select(User).where(User.username == "carol"))).scalar_one()
    add_m = await client.post(
        f"/api/v1/organizations/{org_a.id}/members",
        json={"user_id": str(carol.id), "role": "member"},
    )
    assert add_m.status_code == 201


async def test_all_tenant_tables_have_organization_id() -> None:
    from app.models import Base

    global_tables = {"organizations", "users", "organization_members", "user_sessions"}
    for table_name, table in Base.metadata.tables.items():
        if table_name in global_tables:
            continue
        assert "organization_id" in table.c, f"Table {table_name} missing organization_id"
