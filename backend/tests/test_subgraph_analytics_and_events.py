"""Wave 2 tests: bounded Cytoscape subgraph, token/health analytics, subscriptions, SSE & HMAC."""

import json
from typing import Any
from uuid import UUID

import pytest
from app.core.config import get_settings
from app.domain import events as events_mod
from app.domain.events import event_hub, sign_webhook_payload
from app.domain.indexing.service import index_repository_snapshot
from app.intelligence.snapshot import SnapshotBundle, SnapshotFile
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org

CORE_V1 = "export function computeTax(a: number): number { return a * 0.1; }\n"
CORE_V2 = "export function computeTax(a: number, r: number): number { return a * r; }\n"
CONSUMER = (
    "import { computeTax } from './index';\n"
    "export function checkout(x: number) { return computeTax(x); }\n"
)


def _bundle(files: dict[str, str]) -> SnapshotBundle:
    return SnapshotBundle(
        files={
            path: SnapshotFile(path=path, content=body.encode("utf-8"))
            for path, body in files.items()
        }
    )


async def test_bounded_subgraph_and_repository_analytics(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    event_hub.clear()
    cookie_name = get_settings().session_cookie_name
    _alice, org_a, sess_alice = await create_user_with_org(
        db_session, username="alice-w2", org_slug="org-w2-alpha"
    )
    _eve, _org_b, sess_eve = await create_user_with_org(
        db_session, username="eve-w2", org_slug="org-w2-beta"
    )

    client.cookies.set(cookie_name, sess_alice)
    repo_id = (
        await client.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org_a.id),
                "provider_repo_id": "620",
                "owner": "alpha",
                "name": "graph-repo",
            },
        )
    ).json()["id"]

    # Index commit c1 (base) and c2 (signature change on core.ts impacting index.ts & consumer.ts)
    await index_repository_snapshot(
        db_session,
        organization_id=org_a.id,
        repository_id=UUID(repo_id),
        branch_name="main",
        commit_sha="c111111111",
        bundle=_bundle(
            {
                "src/core.ts": CORE_V1,
                "src/index.ts": "export * from './core';\n",
                "src/consumer.ts": CONSUMER,
            }
        ),
    )
    await index_repository_snapshot(
        db_session,
        organization_id=org_a.id,
        repository_id=UUID(repo_id),
        branch_name="main",
        commit_sha="c222222222",
        parent_shas=["c111111111"],
        bundle=_bundle(
            {
                "src/core.ts": CORE_V2,
                "src/index.ts": "export * from './core';\n",
                "src/consumer.ts": CONSUMER,
            }
        ),
    )

    # Link a context record and checkpoint to src/core.ts & src/consumer.ts
    await client.post(
        "/api/v1/contexts",
        json={
            "repository_id": repo_id,
            "context_type": "interface",
            "title": "Tax calculation contract",
            "content": "computeTax expects net amount before discounts.",
            "source_type": "developer",
            "source_reference": "spec-tax",
            "related_files": ["src/core.ts"],
        },
    )
    await client.post(
        "/api/v1/checkpoints",
        json={
            "repository_id": repo_id,
            "task_id": "TASK-TAX",
            "task_title": "Update checkout tax",
            "task_objective": "Adopt rate param",
            "modified_files": ["src/consumer.ts"],
        },
    )

    # Trigger two retrievals (miss + cache hit) to populate RetrievalEvent telemetry
    r1 = await client.post(
        "/api/v1/contexts/retrieve",
        json={"repository_id": repo_id, "task": "computeTax", "files": ["src/core.ts"]},
    )
    r2 = await client.post(
        "/api/v1/contexts/retrieve",
        json={"repository_id": repo_id, "task": "computeTax", "files": ["src/core.ts"]},
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json()["token_metadata"]["cache_hit"] is True

    # Full subgraph verification (REQ-071, REQ-074 non-color labels & line styles)
    sg = await client.get(f"/api/v1/repositories/{repo_id}/subgraph")
    assert sg.status_code == 200
    sg_body = sg.json()
    assert sg_body["commit_sha"] == "c222222222"
    assert sg_body["truncated"] is False
    nodes_by_id = {n["id"]: n for n in sg_body["nodes"]}
    assert nodes_by_id["file:src/core.ts"]["changed"] is True
    assert nodes_by_id["file:src/core.ts"]["status_label"] == "changed"
    assert nodes_by_id["file:src/core.ts"]["context_count"] == 1
    assert nodes_by_id["file:src/consumer.ts"]["task_ids"] == ["TASK-TAX"]
    assert nodes_by_id["file:src/consumer.ts"]["status_label"] in ("high_impact", "warning_impact")

    edge_styles = {
        (e["source"], e["target"], e["edge_type"]): e["line_style"] for e in sg_body["edges"]
    }
    assert edge_styles[("file:src/index.ts", "file:src/core.ts", "reexports")] == "dashed"
    assert edge_styles[("file:src/consumer.ts", "file:src/index.ts", "imports")] == "solid"

    # Neighborhood expansion around file:src/index.ts at depth=1 and only_changed filter
    nb = await client.get(
        f"/api/v1/repositories/{repo_id}/subgraph?focus_key=file:src/index.ts&depth=1"
    )
    assert nb.status_code == 200
    nb_ids = {n["id"] for n in nb.json()["nodes"]}
    assert {"file:src/index.ts", "file:src/core.ts", "file:src/consumer.ts"}.issubset(nb_ids)

    changed_only = await client.get(f"/api/v1/repositories/{repo_id}/subgraph?only_changed=true")
    assert all(n["changed"] is True for n in changed_only.json()["nodes"])

    # Analytics endpoint verification (REQ-073)
    an = await client.get(f"/api/v1/repositories/{repo_id}/analytics")
    assert an.status_code == 200
    an_body = an.json()
    assert an_body["retrieval_summary"]["total_requests"] == 2
    assert an_body["retrieval_summary"]["cache_hits"] == 1
    assert an_body["retrieval_summary"]["cache_hit_rate"] == 0.5
    assert an_body["retrieval_summary"]["total_estimated_tokens"] > 0
    assert an_body["context_health"]["total_records"] == 1
    assert an_body["context_health"]["unacknowledged_impacts"] >= 1

    # Cross-tenant 404 isolation on both subgraph and analytics
    client.cookies.set(cookie_name, sess_eve)
    assert (await client.get(f"/api/v1/repositories/{repo_id}/subgraph")).status_code == 404
    assert (await client.get(f"/api/v1/repositories/{repo_id}/analytics")).status_code == 404


async def test_subscriptions_hmac_webhooks_and_sse_stream(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_hub.clear()
    delivered: list[dict[str, Any]] = []

    async def _fake_deliver(url: str, body_bytes: bytes, headers: dict[str, str]) -> int:
        delivered.append({"url": url, "body": body_bytes, "headers": headers})
        return 200

    monkeypatch.setattr(events_mod, "deliver_webhook", _fake_deliver)

    cookie_name = get_settings().session_cookie_name
    _alice, org_a, sess_alice = await create_user_with_org(
        db_session, username="alice-sub", org_slug="org-sub-alpha"
    )
    _eve, _org_b, sess_eve = await create_user_with_org(
        db_session, username="eve-sub", org_slug="org-sub-beta"
    )

    client.cookies.set(cookie_name, sess_alice)
    repo_id = (
        await client.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org_a.id),
                "provider_repo_id": "621",
                "owner": "alpha",
                "name": "events-repo",
            },
        )
    ).json()["id"]

    # Reject non-http(s) callback URLs
    bad_sub = await client.post(
        "/api/v1/subscriptions",
        json={"repository_id": repo_id, "callback_url": "file:///etc/passwd"},
    )
    assert bad_sub.status_code == 400

    sub_resp = await client.post(
        "/api/v1/subscriptions",
        json={
            "repository_id": repo_id,
            "callback_url": "http://subscriber.local/hooks/maccs",
            "secret": "super-secret-signing-key-1234",
            "event_types": ["repository.indexed", "context.conflict_created"],
        },
    )
    assert sub_resp.status_code == 201
    sub_id = sub_resp.json()["id"]
    assert sub_resp.json()["secret"] == "super-secret-signing-key-1234"

    # List subscriptions omits signing secret
    listed = await client.get(f"/api/v1/subscriptions?repository_id={repo_id}")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert "secret" not in listed.json()[0]

    # Foreign tenant receives 404 on list, stream, and delete
    client.cookies.set(cookie_name, sess_eve)
    assert (await client.get(f"/api/v1/subscriptions?repository_id={repo_id}")).status_code == 404
    assert (
        await client.get(f"/api/v1/subscriptions/stream?repository_id={repo_id}&once=true")
    ).status_code == 404
    assert (await client.delete(f"/api/v1/subscriptions/{sub_id}")).status_code == 404

    # Trigger indexing -> fires HMAC-signed webhook & populates tenant SSE stream
    client.cookies.set(cookie_name, sess_alice)
    await index_repository_snapshot(
        db_session,
        organization_id=org_a.id,
        repository_id=UUID(repo_id),
        branch_name="main",
        commit_sha="e111111111",
        bundle=_bundle({"src/app.ts": "export const VERSION = 1;\n"}),
    )

    assert len(delivered) == 1
    hook = delivered[0]
    assert hook["url"] == "http://subscriber.local/hooks/maccs"
    assert hook["headers"]["X-MACCS-Event"] == "repository.indexed"
    expected_sig = sign_webhook_payload("super-secret-signing-key-1234", hook["body"])
    assert hook["headers"]["X-MACCS-Signature-256"] == expected_sig
    parsed_hook = json.loads(hook["body"].decode("utf-8"))
    assert parsed_hook["payload"]["commit_sha"] == "e111111111"

    # SSE stream delivers event with text/event-stream framing
    sse_resp = await client.get(f"/api/v1/subscriptions/stream?repository_id={repo_id}&once=true")
    assert sse_resp.status_code == 200
    assert sse_resp.headers["content-type"].startswith("text/event-stream")
    assert "event: repository.indexed" in sse_resp.text
    assert "e111111111" in sse_resp.text

    # Delete subscription -> 204
    del_resp = await client.delete(f"/api/v1/subscriptions/{sub_id}")
    assert del_resp.status_code == 204
    assert (await client.get(f"/api/v1/subscriptions?repository_id={repo_id}")).json() == []
