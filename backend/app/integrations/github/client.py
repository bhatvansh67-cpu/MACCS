"""Minimal GitHub App client: RS256 JWT -> installation token -> capped tarball fetch."""

import time
from pathlib import Path
from typing import Any

import httpx
import jwt


class GitHubClientError(Exception):
    """Raised on GitHub API failures."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


def load_private_key(inline_pem: str, key_path: str) -> str:
    if inline_pem:
        # Support literal "\n" escapes commonly used in env vars.
        return inline_pem.replace("\\n", "\n")
    if key_path:
        return Path(key_path).read_text(encoding="utf-8")
    raise GitHubClientError("GitHub App private key is not configured", retryable=False)


def build_app_jwt(app_id: str, private_key_pem: str, *, now: int | None = None) -> str:
    ts = int(time.time()) if now is None else now
    payload = {"iat": ts - 60, "exp": ts + 540, "iss": app_id}
    return jwt.encode(payload, private_key_pem, algorithm="RS256")


class GitHubAppClient:
    def __init__(
        self,
        *,
        app_id: str,
        private_key_pem: str,
        api_base_url: str = "https://api.github.com",
        timeout_seconds: float = 30.0,
    ) -> None:
        self._app_id = app_id
        self._private_key_pem = private_key_pem
        self._api_base_url = api_base_url.rstrip("/")
        self._timeout = timeout_seconds

    async def get_installation_token(self, installation_id: str) -> str:
        app_jwt = build_app_jwt(self._app_id, self._private_key_pem)
        url = f"{self._api_base_url}/app/installations/{installation_id}/access_tokens"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {app_jwt}",
                    "Accept": "application/vnd.github+json",
                },
            )
        if resp.status_code in (401, 403, 404):
            raise GitHubClientError(
                f"GitHub installation token rejected ({resp.status_code})", retryable=False
            )
        if resp.status_code >= 400:
            raise GitHubClientError(
                f"GitHub installation token failed ({resp.status_code})", retryable=True
            )
        token = resp.json().get("token")
        if not isinstance(token, str) or not token:
            raise GitHubClientError("GitHub response missing installation token", retryable=True)
        return token

    async def list_installation_repositories(self, installation_id: str) -> list[dict[str, Any]]:
        token = await self.get_installation_token(installation_id)
        url = f"{self._api_base_url}/installation/repositories?per_page=100"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                },
            )
        if resp.status_code >= 400:
            raise GitHubClientError(
                f"GitHub repositories listing failed ({resp.status_code})", retryable=True
            )
        repos = resp.json().get("repositories")
        return list(repos) if isinstance(repos, list) else []

    async def download_tarball(
        self,
        *,
        installation_id: str,
        owner: str,
        repo: str,
        ref: str,
        max_bytes: int,
    ) -> bytes:
        token = await self.get_installation_token(installation_id)
        url = f"{self._api_base_url}/repos/{owner}/{repo}/tarball/{ref}"
        chunks: list[bytes] = []
        total = 0
        async with (
            httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client,
            client.stream(
                "GET",
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                },
            ) as resp,
        ):
            if resp.status_code in (401, 403, 404):
                raise GitHubClientError(
                    f"GitHub tarball unavailable ({resp.status_code})", retryable=False
                )
            if resp.status_code >= 400:
                raise GitHubClientError(
                    f"GitHub tarball download failed ({resp.status_code})", retryable=True
                )
            async for chunk in resp.aiter_bytes(chunk_size=65536):
                total += len(chunk)
                if total > max_bytes:
                    raise GitHubClientError(
                        f"Archive exceeds maximum allowed size ({max_bytes} bytes)",
                        retryable=False,
                    )
                chunks.append(chunk)
        return b"".join(chunks)
