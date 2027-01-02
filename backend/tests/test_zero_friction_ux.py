from unittest.mock import AsyncMock, patch

from app.core.config import get_settings
from app.integrations.mcp.server import MACCS_MCP_INSTRUCTIONS, build_mcp_server
from app.models.identity import RepositoryInstallation
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


def test_mcp_server_exposes_automatic_agent_instructions() -> None:
    mcp = build_mcp_server(base_url="http://test", api_key_getter=lambda: "maccs_ak_dummy")
    assert mcp.instructions == MACCS_MCP_INSTRUCTIONS
    assert "retrieve_project_context" in (mcp.instructions or "")
    assert "analyze_change_impact" in (mcp.instructions or "")
    assert "save_checkpoint" in (mcp.instructions or "")


async def test_mcp_oauth_discovery_endpoints_and_401_hint(client: AsyncClient) -> None:
    pr = await client.get("/.well-known/oauth-protected-resource")
    assert pr.status_code == 200
    assert pr.json()["resource"].endswith("/mcp")

    as_meta = await client.get("/.well-known/oauth-authorization-server")
    assert as_meta.status_code == 200
    assert as_meta.json()["authorization_endpoint"].endswith("/api/v1/auth/github")

    unauth = await client.post("/mcp/", json={})
    assert unauth.status_code == 401
    assert "oauth-protected-resource" in unauth.headers["www-authenticate"]


async def test_github_repo_picker_scoped_to_org_and_graceful_when_unconfigured(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    _u1, org1, sess1 = await create_user_with_org(db_session, username="gh-u1", org_slug="gh-org-1")
    _u2, org2, _sess2 = await create_user_with_org(
        db_session, username="gh-u2", org_slug="gh-org-2"
    )
    db_session.add_all(
        [
            RepositoryInstallation(
                organization_id=org1.id,
                provider="github",
                provider_installation_id="10001",
                account_login="gh-org-1",
            ),
            RepositoryInstallation(
                organization_id=org2.id,
                provider="github",
                provider_installation_id="20002",
                account_login="gh-org-2",
            ),
        ]
    )
    await db_session.commit()

    client.cookies.set(cookie_name, sess1)

    # Unconfigured GitHub App returns clean empty state
    unconf = await client.get("/api/v1/github/repos")
    assert unconf.status_code == 200
    assert unconf.json() == {"configured": False, "repos": []}

    # Configured GitHub App returns ONLY org1 installation repos
    with (
        patch.dict(
            "os.environ",
            {"GITHUB_APP_ID": "12345", "GITHUB_APP_PRIVATE_KEY": "fake-pem"},
        ),
        patch(
            "app.api.v1.github.GitHubAppClient.list_installation_repositories",
            new=AsyncMock(
                return_value=[
                    {
                        "id": 42,
                        "name": "web-app",
                        "full_name": "gh-org-1/web-app",
                        "default_branch": "main",
                        "private": True,
                        "owner": {"login": "gh-org-1"},
                    }
                ]
            ),
        ),
    ):
        get_settings.cache_clear()
        try:
            resp = await client.get("/api/v1/github/repos")
        finally:
            get_settings.cache_clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert len(body["repos"]) == 1
    assert body["repos"][0]["full_name"] == "gh-org-1/web-app"
    assert body["repos"][0]["organization_id"] == str(org1.id)
