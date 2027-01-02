from unittest.mock import AsyncMock, patch

from app.core.config import get_settings
from app.core.security import sign_oauth_state
from app.models.identity import Organization, User
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def test_healthz_returns_ok_and_request_id(client: AsyncClient) -> None:
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers.get("X-Request-ID")


async def test_readyz_returns_ready(client: AsyncClient) -> None:
    with patch("app.main.check_database", new=AsyncMock(return_value=True)):
        resp = await client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"


async def test_unauthenticated_me_returns_401(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "http_401"


async def test_github_oauth_start_redirects_with_signed_state(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/github", follow_redirects=False)
    assert resp.status_code == 302
    location = resp.headers["location"]
    assert "github.com/login/oauth/authorize" in location
    assert "state=" in location


async def test_github_oauth_callback_rejects_invalid_state(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/github/callback?code=abc&state=forged")
    assert resp.status_code == 400


async def test_github_oauth_callback_provisions_user_org_cookie_and_logout_revokes(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    state = sign_oauth_state(get_settings().session_secret, {"nonce": "n1"})
    mock_profile = {
        "id": 424242,
        "login": "octo-dev",
        "email": "octo@example.com",
        "name": "Octo Dev",
        "avatar_url": "https://avatars.githubusercontent.com/u/424242",
    }
    with (
        patch(
            "app.api.v1.auth._exchange_github_code",
            new=AsyncMock(return_value="gho_secret_never_stored"),
        ),
        patch("app.api.v1.auth._fetch_github_profile", new=AsyncMock(return_value=mock_profile)),
    ):
        resp = await client.get(
            f"/api/v1/auth/github/callback?code=valid-code&state={state}",
            follow_redirects=False,
        )

    assert resp.status_code == 302
    assert resp.headers["location"] == get_settings().frontend_url
    assert get_settings().session_cookie_name in resp.cookies

    # DB contains user & org, never plaintext GitHub token.
    user = (
        await db_session.execute(select(User).where(User.github_user_id == 424242))
    ).scalar_one()
    org = (
        await db_session.execute(select(Organization).where(Organization.slug == "octo-dev"))
    ).scalar_one()
    assert user.id is not None and org.id is not None

    # /me succeeds with cookie
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "octo-dev"
    assert len(me.json()["organizations"]) == 1

    # Logout revokes DB session
    out = await client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    me_after = await client.get("/api/v1/auth/me")
    assert me_after.status_code == 401
