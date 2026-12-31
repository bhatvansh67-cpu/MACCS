from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.config import get_settings
from app.models.context import ContextRecord
from app.models.enums import ContextType, SourceType, VerificationStatus
from app.models.identity import AuditEvent
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def test_audit_search_export_retention_and_erasure(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie = get_settings().session_cookie_name
    _a, org, sess = await create_user_with_org(db_session, username="ret-a", org_slug="ret-a")
    _b, _org_b, sess_b = await create_user_with_org(db_session, username="ret-b", org_slug="ret-b")
    client.cookies.set(cookie, sess)
    repo_id = (
        await client.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org.id),
                "provider_repo_id": "700",
                "owner": "o",
                "name": "r",
            },
        )
    ).json()["id"]

    hits = (
        await client.get(f"/api/v1/audit?organization_id={org.id}&action=repository.registered")
    ).json()
    assert len(hits) == 1
    csv_body = (await client.get(f"/api/v1/audit/export?organization_id={org.id}&fmt=csv")).text
    assert csv_body.startswith("id,created_at") and "repository.registered" in csv_body
    nd = (await client.get(f"/api/v1/audit/export?organization_id={org.id}")).text.splitlines()
    assert "repository.registered" in nd[0] or any("repository.registered" in ln for ln in nd)

    # Cross-tenant: 404
    client.cookies.set(cookie, sess_b)
    assert (await client.get(f"/api/v1/audit?organization_id={org.id}")).status_code == 404
    assert (
        await client.put("/api/v1/retention/policy", json={"organization_id": str(org.id)})
    ).status_code == 404

    # Retention: tombstone old context; audit floor (>=30 days) keeps fresh audit rows
    client.cookies.set(cookie, sess)
    old = ContextRecord(
        organization_id=org.id,
        repository_id=UUID(repo_id),
        context_type=ContextType.DISCOVERY,
        title="old",
        content="secret-free old body",
        structured_payload={"k": "v"},
        source_type=SourceType.DEVELOPER,
        source_reference="x",
        verification_status=VerificationStatus.VERIFIED,
    )
    db_session.add(old)
    await db_session.commit()
    old.created_at = datetime.now(UTC) - timedelta(days=40)
    await db_session.commit()
    old_id = old.id

    assert (
        await client.put(
            "/api/v1/retention/policy",
            json={
                "organization_id": str(org.id),
                "context_retention_days": 30,
                "audit_retention_days": 30,
            },
        )
    ).status_code == 200
    run = (await client.post("/api/v1/retention/run", json={"organization_id": str(org.id)})).json()
    assert run == {"contexts_tombstoned": 1, "audit_purged": 0}
    await db_session.refresh(old)
    assert old.id == old_id and old.deleted_at is not None
    assert old.content.startswith("[tombstoned") and old.structured_payload == {}
    assert old.verification_status == VerificationStatus.VERIFIED

    # Erasure: owner only, removes derived data, audited
    assert (
        await client.delete(f"/api/v1/retention/repositories/{repo_id}/data")
    ).status_code == 204
    left = (
        (
            await db_session.execute(
                select(ContextRecord).where(ContextRecord.repository_id == UUID(repo_id))
            )
        )
        .scalars()
        .all()
    )
    assert left == []
    actions = {
        e.action
        for e in (
            await db_session.execute(select(AuditEvent).where(AuditEvent.organization_id == org.id))
        ).scalars()
    }
    assert {"retention.policy_set", "retention.run", "retention.repository_erased"} <= actions
