import httpx
from app.core.config import get_settings
from app.core.database import get_db
from app.integrations.mcp.server import build_mcp_server
from app.main import create_app
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def test_mcp_mount_requires_agent_bearer_key(client: AsyncClient) -> None:
    resp = await client.post("/mcp/", json={})
    assert resp.status_code == 401


async def test_mcp_tool_catalog_and_end_to_end_dispatch(db_session: AsyncSession) -> None:
    app = create_app()

    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    transport = httpx.ASGITransport(app=app)

    _alice, org, sess = await create_user_with_org(
        db_session, username="mcp-alice", org_slug="mcp-org"
    )
    cookie_name = get_settings().session_cookie_name
    async with httpx.AsyncClient(transport=transport, base_url="http://maccs.internal") as ac:
        ac.cookies.set(cookie_name, sess)
        repo_resp = await ac.post(
            "/api/v1/repositories",
            json={
                "organization_id": str(org.id),
                "provider_repo_id": "999",
                "owner": "mcp-org",
                "name": "mcp-repo",
            },
        )
        repo_id = repo_resp.json()["id"]
        agent = await ac.post(
            "/api/v1/agents",
            json={"organization_id": str(org.id), "name": "mcp-agent"},
        )
        key_resp = await ac.post(
            f"/api/v1/agents/{agent.json()['id']}/keys",
            json={"name": "mcp-key", "scopes": ["*"]},
        )
        api_key = key_resp.json()["api_key"]

    mcp = build_mcp_server(
        base_url="http://maccs.internal",
        api_key_getter=lambda: api_key,
        transport_override=transport,
    )
    tool_names = {t.name for t in await mcp.list_tools()}
    assert {
        "get_repository_overview",
        "retrieve_project_context",
        "search_code_symbols",
        "get_dependency_context",
        "save_context",
        "save_checkpoint",
        "recover_checkpoint",
        "check_context_freshness",
        "get_agent_activity",
        "analyze_change_impact",
        "acknowledge_impact_warning",
    }.issubset(tool_names)

    # Dispatch save_context + save_checkpoint + recover_checkpoint through MCP tools
    _content, saved = await mcp.call_tool(
        "save_context",
        {
            "repository_id": repo_id,
            "context_type": "implementation_fact",
            "title": "MCP fact",
            "content": "Uses bearer maccs_ak keys.",
            "source_type": "agent",
            "source_reference": "mcp-test",
        },
    )
    assert saved["verification_status"] == "unverified"

    _c2, _cp = await mcp.call_tool(
        "save_checkpoint",
        {
            "repository_id": repo_id,
            "task_id": "mcp-task-1",
            "task_title": "Verify MCP",
            "task_objective": "Confirm tool dispatch",
        },
    )
    _c3, rec = await mcp.call_tool(
        "recover_checkpoint",
        {"repository_id": repo_id, "task_id": "mcp-task-1"},
    )
    assert rec["checkpoint"]["task_id"] == "mcp-task-1"
    assert rec["untrusted_data"] is True

    _c4, impact_res = await mcp.call_tool(
        "analyze_change_impact",
        {"repository_id": repo_id, "unacknowledged_only": True},
    )
    assert impact_res["untrusted_data"] is True
    assert impact_res["items"] == []

    _c5, fresh_res = await mcp.call_tool(
        "check_context_freshness",
        {"repository_id": repo_id, "context_id": saved["id"]},
    )
    assert fresh_res["freshness_status"] == "unknown"
