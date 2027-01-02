"""GitHub App repository picker endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ActorContext
from app.integrations.github.client import GitHubAppClient, GitHubClientError, load_private_key
from app.models.identity import RepositoryInstallation

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/repos")
async def list_github_app_repos(
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    """List repositories accessible via the user's active GitHub App installations."""
    settings = get_settings()
    if not settings.github_app_id or (
        not settings.github_app_private_key and not settings.github_app_private_key_path
    ):
        return {"configured": False, "repos": []}

    org_ids = actor.member_org_ids()
    if not org_ids:
        return {"configured": True, "repos": []}

    installs = (
        (
            await db.execute(
                select(RepositoryInstallation).where(
                    RepositoryInstallation.organization_id.in_(org_ids),
                    RepositoryInstallation.provider == "github",
                    RepositoryInstallation.revoked_at.is_(None),
                    RepositoryInstallation.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if not installs:
        return {"configured": True, "repos": []}

    try:
        pem = load_private_key(
            settings.github_app_private_key, settings.github_app_private_key_path
        )
        gh = GitHubAppClient(
            app_id=settings.github_app_id,
            private_key_pem=pem,
            api_base_url=settings.github_api_base_url,
        )
    except GitHubClientError:
        return {"configured": False, "repos": []}

    items: list[dict[str, Any]] = []
    for install in installs:
        try:
            raw_repos = await gh.list_installation_repositories(install.provider_installation_id)
        except GitHubClientError:
            continue
        for r in raw_repos:
            owner_obj = r.get("owner") or {}
            owner_login = str(owner_obj.get("login", "")) if isinstance(owner_obj, dict) else ""
            name = str(r.get("name", ""))
            if not owner_login or not name or r.get("id") is None:
                continue
            items.append(
                {
                    "organization_id": str(install.organization_id),
                    "installation_id": str(install.id),
                    "provider_repo_id": str(r["id"]),
                    "owner": owner_login,
                    "name": name,
                    "full_name": str(r.get("full_name") or f"{owner_login}/{name}"),
                    "default_branch": str(r.get("default_branch") or "main"),
                    "visibility": "private" if r.get("private", True) else "public",
                }
            )
    return {"configured": True, "repos": items}
