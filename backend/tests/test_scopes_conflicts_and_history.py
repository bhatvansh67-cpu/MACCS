"""Wave 1 tests: scopes, decision rationale, conflict workflow, and checkpoint history."""

from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.security import generate_session_token
from app.intelligence.compression import retrieval_cache
from app.models.enums import MemberRole
from app.models.identity import AuditEvent, OrganizationMember, User, UserSession
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def _add_org_member_with_session(
    db: AsyncSession, *, org_id: object, username: str, role: MemberRole = MemberRole.MEMBER
) -> tuple[User, str]:
    user = User(username=username, display_name=username)
    db.add(user)
    await db.flush()
    db.add(OrganizationMember(organization_id=org_id, user_id=user.id, role=role))  # type: ignore[arg-type]
    raw_session, token_hash = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    await db.commit()
    return user, raw_session


async def test_private_vs_shared_scopes_and_cache_eviction(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    retrieval_cache.clear()
    cookie_name = get_settings().session_cookie_name
    _alice, org_a, sess_alice = await create_user_with_org(
        db_session, username="alice-s6", org_slug="org-s6-alpha"
    )
    _bob, sess_bob = await _add_org_member_with_session(
        db_session, org_id=org_a.id, username="bob-s6"
    )

    client.cookies.set(cookie_name, sess_alice)
    repo_resp = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org_a.id),
            "provider_repo_id": "601",
            "owner": "alpha",
            "name": "scopes-repo",
        },
    )
    assert repo_resp.status_code == 201
    repo_id = repo_resp.json()["id"]

    # Create two agents in the same org
    ag1_resp = await client.post(
        "/api/v1/agents", json={"organization_id": str(org_a.id), "name": "agent-one"}
    )
    ag2_resp = await client.post(
        "/api/v1/agents", json={"organization_id": str(org_a.id), "name": "agent-two"}
    )
    scopes = ["repo:read", "context:read", "context:write", "checkpoint:read", "checkpoint:write"]
    k1 = (
        await client.post(
            f"/api/v1/agents/{ag1_resp.json()['id']}/keys",
            json={"name": "k1", "scopes": scopes},
        )
    ).json()["api_key"]
    k2 = (
        await client.post(
            f"/api/v1/agents/{ag2_resp.json()['id']}/keys",
            json={"name": "k2", "scopes": scopes},
        )
    ).json()["api_key"]

    # Alice publishes a shared architectural decision with structured rationale & rejected alts
    shared_resp = await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "context_type": "architecture_decision",
            "title": "Auth token transport",
            "content": (
                "```ts\n// Use HttpOnly session cookies for browser auth\n```\n\n\n"
                "Keep cookies strict."
            ),
            "source_type": "developer",
            "source_reference": "ADR-006",
            "scope": "shared",
            "decision_rationale": "Prevents XSS token exfiltration   across browser tabs.",
            "rejected_alternatives": ["localStorage bearer JWT", "query-string token"],
        },
    )
    assert shared_resp.status_code == 201
    shared_body = shared_resp.json()
    assert shared_body["scope"] == "shared"
    assert shared_body["decision_rationale"].startswith("Prevents XSS")
    assert shared_body["rejected_alternatives"] == [
        "localStorage bearer JWT",
        "query-string token",
    ]

    # Alice publishes a private scratch note
    alice_priv = await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "context_type": "task_state",
            "title": "Alice private auth wip",
            "content": "Investigating cookie SameSite edge case locally.",
            "source_type": "developer",
            "source_reference": "scratch-1",
            "scope": "private",
        },
    )
    assert alice_priv.status_code == 201
    alice_priv_id = alice_priv.json()["id"]

    # Agent 1 publishes a private note
    client.cookies.clear()
    ag1_priv = await client.post(
        "/api/v1/contexts",
        headers={"Authorization": f"Bearer {k1}"},
        json={
            "repository_id": repo_id,
            "context_type": "discovery",
            "title": "Agent1 private auth note",
            "content": "Private scratchpad for cookie parser.",
            "source_type": "agent",
            "source_reference": "ag1-note",
            "scope": "private",
        },
    )
    assert ag1_priv.status_code == 201
    ag1_priv_id = ag1_priv.json()["id"]

    # Agent 1 sees shared + its own private record, NOT Alice's private record
    ag1_list = await client.get(
        f"/api/v1/contexts?repository_id={repo_id}",
        headers={"Authorization": f"Bearer {k1}"},
    )
    assert ag1_list.status_code == 200
    assert {i["id"] for i in ag1_list.json()["items"]} == {shared_body["id"], ag1_priv_id}
    assert (
        await client.get(
            f"/api/v1/contexts/{alice_priv_id}",
            headers={"Authorization": f"Bearer {k1}"},
        )
    ).status_code == 404

    # Agent 2 sees ONLY shared record (404 on both Alice's and Agent 1's private records)
    ag2_ret_1 = await client.post(
        "/api/v1/contexts/retrieve",
        headers={"Authorization": f"Bearer {k2}"},
        json={"repository_id": repo_id, "task": "cookie auth", "compress": True, "use_cache": True},
    )
    assert ag2_ret_1.status_code == 200
    ret_items = ag2_ret_1.json()["items"]
    assert [i["id"] for i in ret_items] == [shared_body["id"]]
    # Rationale & rejected alternatives preserved through lossless compression (REQ-027)
    assert (
        ret_items[0]["decision_rationale"] == "Prevents XSS token exfiltration across browser tabs."
    )
    assert ret_items[0]["rejected_alternatives"] == [
        "localStorage bearer JWT",
        "query-string token",
    ]
    assert ag2_ret_1.json()["token_metadata"]["cache_hit"] is False

    # Repeat retrieval hits cache
    ag2_ret_2 = await client.post(
        "/api/v1/contexts/retrieve",
        headers={"Authorization": f"Bearer {k2}"},
        json={"repository_id": repo_id, "task": "cookie auth", "compress": True, "use_cache": True},
    )
    assert ag2_ret_2.json()["token_metadata"]["cache_hit"] is True

    # Bob (same org user) gets 404 on Alice's private record & Agent 1's private record
    client.cookies.set(cookie_name, sess_bob)
    assert (await client.get(f"/api/v1/contexts/{alice_priv_id}")).status_code == 404
    assert (await client.get(f"/api/v1/contexts/{ag1_priv_id}")).status_code == 404
    assert (
        await client.post(
            f"/api/v1/contexts/{alice_priv_id}/verify",
            json={"verification_status": "verified"},
        )
    ).status_code == 404

    # Bob verifies the shared record -> evicts repo retrieval cache immediately!
    ver = await client.post(
        f"/api/v1/contexts/{shared_body['id']}/verify",
        json={"verification_status": "verified"},
    )
    assert ver.status_code == 200

    client.cookies.clear()
    ag2_ret_3 = await client.post(
        "/api/v1/contexts/retrieve",
        headers={"Authorization": f"Bearer {k2}"},
        json={"repository_id": repo_id, "task": "cookie auth", "compress": True, "use_cache": True},
    )
    assert ag2_ret_3.json()["token_metadata"]["cache_hit"] is False
    assert ag2_ret_3.json()["items"][0]["verification_status"] == "verified"


async def test_conflict_resolution_and_checkpoint_supersession_history(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    alice, org_a, sess_alice = await create_user_with_org(
        db_session, username="alice-c6", org_slug="org-c6-alpha"
    )
    _eve, _org_b, sess_eve = await create_user_with_org(
        db_session, username="eve-c6", org_slug="org-c6-beta"
    )

    client.cookies.set(cookie_name, sess_alice)
    repo_id = (
        await client.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org_a.id),
                "provider_repo_id": "602",
                "owner": "alpha",
                "name": "conflicts-repo",
            },
        )
    ).json()["id"]

    ag_id = (
        await client.post(
            "/api/v1/agents", json={"organization_id": str(org_a.id), "name": "conflict-agent"}
        )
    ).json()["id"]
    ag_key = (
        await client.post(
            f"/api/v1/agents/{ag_id}/keys",
            json={
                "name": "ck",
                "scopes": ["context:read", "context:write", "checkpoint:read", "checkpoint:write"],
            },
        )
    ).json()["api_key"]

    c1 = (
        await client.post(
            "/api/v1/contexts",
            json={
                "repository_id": repo_id,
                "context_type": "interface",
                "title": "Error envelope v1",
                "content": "Return {error: {code, message}} on 4xx.",
                "source_type": "developer",
                "source_reference": "doc-1",
            },
        )
    ).json()["id"]
    c2 = (
        await client.post(
            "/api/v1/contexts",
            json={
                "repository_id": repo_id,
                "context_type": "interface",
                "title": "Error envelope RFC7807",
                "content": "Return Problem Details JSON on 4xx.",
                "source_type": "developer",
                "source_reference": "doc-2",
            },
        )
    ).json()["id"]

    # Agents cannot flag conflicts (403 human-only)
    client.cookies.clear()
    ag_flag = await client.post(
        "/api/v1/contexts/conflicts",
        headers={"Authorization": f"Bearer {ag_key}"},
        json={
            "repository_id": repo_id,
            "record_a_id": c1,
            "record_b_id": c2,
            "reason": "Contradictory error schema",
        },
    )
    assert ag_flag.status_code == 403

    # Human flags conflict -> 201 and both records marked conflicted
    client.cookies.set(cookie_name, sess_alice)
    flag_resp = await client.post(
        "/api/v1/contexts/conflicts",
        json={
            "repository_id": repo_id,
            "record_a_id": c1,
            "record_b_id": c2,
            "reason": "Contradictory 4xx error format",
        },
    )
    assert flag_resp.status_code == 201
    conflict_id = flag_resp.json()["id"]
    assert flag_resp.json()["status"] == "open"
    assert (await client.get(f"/api/v1/contexts/{c1}")).json()[
        "verification_status"
    ] == "conflicted"
    assert (await client.get(f"/api/v1/contexts/{c2}")).json()[
        "verification_status"
    ] == "conflicted"

    # Foreign tenant gets 404 on listing & resolving
    client.cookies.set(cookie_name, sess_eve)
    assert (
        await client.get(f"/api/v1/contexts/conflicts?repository_id={repo_id}")
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/contexts/conflicts/{conflict_id}/resolve", json={})
    ).status_code == 404

    # Agent cannot resolve conflict (403)
    client.cookies.clear()
    assert (
        await client.post(
            f"/api/v1/contexts/conflicts/{conflict_id}/resolve",
            headers={"Authorization": f"Bearer {ag_key}"},
            json={"winning_record_id": c1},
        )
    ).status_code == 403

    # Human resolves conflict choosing c1 as winner
    client.cookies.set(cookie_name, sess_alice)
    open_list = await client.get(f"/api/v1/contexts/conflicts?repository_id={repo_id}&status=open")
    assert len(open_list.json()) == 1

    res_resp = await client.post(
        f"/api/v1/contexts/conflicts/{conflict_id}/resolve",
        json={
            "winning_record_id": c1,
            "resolution_note": "Standardize on {error: {code, message}}",
        },
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "resolved"
    assert res_resp.json()["resolved_by_user_id"] == str(alice.id)
    assert (await client.get(f"/api/v1/contexts/{c1}")).json()["verification_status"] == "verified"
    assert (await client.get(f"/api/v1/contexts/{c2}")).json()[
        "verification_status"
    ] == "unverified"

    audits = (
        (
            await db_session.execute(
                select(AuditEvent).where(
                    AuditEvent.organization_id == org_a.id,
                    AuditEvent.resource_id == conflict_id,
                )
            )
        )
        .scalars()
        .all()
    )
    assert {a.action for a in audits} == {"context.conflict_created", "context.conflict_resolved"}

    # Checkpoint supersession chain (v1 -> v2 -> v3) via /api/v1/checkpoints/history (REQ-036)
    client.cookies.clear()
    cp_ids: list[str] = []
    for step in (1, 2, 3):
        cp_resp = await client.post(
            "/api/v1/checkpoints",
            headers={"Authorization": f"Bearer {ag_key}"},
            json={
                "repository_id": repo_id,
                "task_id": "TASK-600",
                "task_title": f"Step {step}",
                "task_objective": "Build subgraph explorer",
                "completed_work": [f"part-{step}"],
            },
        )
        assert cp_resp.status_code == 201
        cp_ids.append(cp_resp.json()["id"])

    hist = await client.get(
        f"/api/v1/checkpoints/history?repository_id={repo_id}&task_id=TASK-600",
        headers={"Authorization": f"Bearer {ag_key}"},
    )
    assert hist.status_code == 200
    chain = hist.json()
    assert [c["id"] for c in chain] == [cp_ids[2], cp_ids[1], cp_ids[0]]
    assert [c["checkpoint_status"] for c in chain] == ["active", "superseded", "superseded"]
    assert chain[0]["supersedes_id"] == cp_ids[1]
    assert chain[1]["supersedes_id"] == cp_ids[0]
    assert chain[2]["supersedes_id"] is None
