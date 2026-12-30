"""GitHub webhook intake: HMAC verification, payload limit, 100% delivery idempotency."""

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.domain.indexing.queue import enqueue_indexing_job
from app.integrations.github.webhook import payload_digest, verify_github_signature
from app.models.graph import Branch
from app.models.identity import Repository, RepositoryInstallation
from app.models.ops import WebhookDelivery
from app.schemas.indexing import WebhookAckResponse

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

_ZERO_SHA = "0" * 40


def _utcnow() -> datetime:
    return datetime.now(UTC)


@router.post("/github", response_model=WebhookAckResponse)
async def receive_github_webhook(
    request: Request,
    x_github_event: str | None = Header(default=None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(default=None, alias="X-GitHub-Delivery"),
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> WebhookAckResponse:
    settings = get_settings()
    if not settings.github_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub webhook secret is not configured",
        )
    if not x_github_event or not x_github_delivery:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required GitHub webhook headers",
        )

    raw_body = await request.body()
    if len(raw_body) > settings.github_webhook_max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Webhook payload exceeds maximum allowed size",
        )
    if not verify_github_signature(raw_body, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    # Persist delivery record first so duplicates never enqueue duplicate work.
    delivery = WebhookDelivery(
        provider="github",
        delivery_id=x_github_delivery,
        event_type=x_github_event,
        payload_sha256=payload_digest(raw_body),
        status="received",
    )
    db.add(delivery)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        return WebhookAckResponse(
            status="duplicate",
            delivery_id=x_github_delivery,
            event_type=x_github_event,
        )

    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        delivery.status = "invalid_json"
        delivery.error_message = str(exc)[:500]
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload"
        ) from exc

    job_id = None
    if x_github_event == "push":
        ref = str(payload.get("ref", ""))
        after_sha = str(payload.get("after", ""))
        repo_info = payload.get("repository")
        if ref.startswith("refs/heads/") and after_sha and after_sha != _ZERO_SHA:
            if isinstance(repo_info, dict) and repo_info.get("id") is not None:
                provider_repo_id = str(repo_info["id"])
                branch_name = ref.removeprefix("refs/heads/")
                repos = (
                    (
                        await db.execute(
                            select(Repository).where(
                                Repository.provider == "github",
                                Repository.provider_repo_id == provider_repo_id,
                                Repository.deleted_at.is_(None),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for repo in repos:
                    delivery.organization_id = repo.organization_id
                    branch = (
                        await db.execute(
                            select(Branch).where(
                                Branch.repository_id == repo.id, Branch.name == branch_name
                            )
                        )
                    ).scalar_one_or_none()
                    if branch is None:
                        db.add(
                            Branch(
                                organization_id=repo.organization_id,
                                repository_id=repo.id,
                                name=branch_name,
                                latest_commit_sha=after_sha,
                                sync_status="pending",
                            )
                        )
                    else:
                        branch.latest_commit_sha = after_sha
                    job_payload: dict[str, Any] = {
                        "delivery_id": x_github_delivery,
                        "event": "push",
                    }
                    before_sha = str(payload.get("before", ""))
                    if before_sha and before_sha != _ZERO_SHA:
                        job_payload["before_sha"] = before_sha
                    job, _created = await enqueue_indexing_job(
                        db,
                        organization_id=repo.organization_id,
                        repository_id=repo.id,
                        branch_name=branch_name,
                        commit_sha=after_sha,
                        job_type="full_index",
                        payload=job_payload,
                    )
                    job_id = job.id
        delivery.status = "processed"
        delivery.processed_at = _utcnow()
    elif x_github_event == "pull_request":
        action = str(payload.get("action", ""))
        if action not in ("opened", "synchronize", "reopened"):
            delivery.status = "ignored"
            delivery.processed_at = _utcnow()
        else:
            raw_pr = payload.get("pull_request")
            pr_info: dict[str, Any] = raw_pr if isinstance(raw_pr, dict) else {}
            raw_head = pr_info.get("head")
            raw_base = pr_info.get("base")
            head: dict[str, Any] = raw_head if isinstance(raw_head, dict) else {}
            base: dict[str, Any] = raw_base if isinstance(raw_base, dict) else {}
            head_repo = head.get("repo")
            base_repo = base.get("repo")
            same_repo = (
                isinstance(head_repo, dict)
                and isinstance(base_repo, dict)
                and head_repo.get("id") is not None
                and base_repo.get("id") is not None
                and str(head_repo["id"]) == str(base_repo["id"])
            )
            if not same_repo or not isinstance(base_repo, dict):
                delivery.status = "ignored_fork_pr"
                delivery.processed_at = _utcnow()
            else:
                head_sha = str(head.get("sha", ""))
                head_ref = str(head.get("ref", ""))
                base_sha = str(base.get("sha", ""))
                provider_repo_id = str(base_repo["id"])
                if head_sha and head_sha != _ZERO_SHA and head_ref:
                    repos = (
                        (
                            await db.execute(
                                select(Repository).where(
                                    Repository.provider == "github",
                                    Repository.provider_repo_id == provider_repo_id,
                                    Repository.deleted_at.is_(None),
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for repo in repos:
                        delivery.organization_id = repo.organization_id
                        branch = (
                            await db.execute(
                                select(Branch).where(
                                    Branch.repository_id == repo.id, Branch.name == head_ref
                                )
                            )
                        ).scalar_one_or_none()
                        if branch is None:
                            db.add(
                                Branch(
                                    organization_id=repo.organization_id,
                                    repository_id=repo.id,
                                    name=head_ref,
                                    latest_commit_sha=head_sha,
                                    sync_status="pending",
                                )
                            )
                        else:
                            branch.latest_commit_sha = head_sha
                        pr_payload: dict[str, Any] = {
                            "delivery_id": x_github_delivery,
                            "event": "pull_request",
                            "action": action,
                        }
                        if base_sha and base_sha != _ZERO_SHA:
                            pr_payload["base_sha"] = base_sha
                        job, _created = await enqueue_indexing_job(
                            db,
                            organization_id=repo.organization_id,
                            repository_id=repo.id,
                            branch_name=head_ref,
                            commit_sha=head_sha,
                            job_type="incremental_sync",
                            payload=pr_payload,
                        )
                        job_id = job.id
                delivery.status = "processed"
                delivery.processed_at = _utcnow()
    elif x_github_event == "installation":
        action = str(payload.get("action", ""))
        install_info = payload.get("installation")
        if isinstance(install_info, dict) and install_info.get("id") is not None:
            provider_install_id = str(install_info["id"])
            install = (
                await db.execute(
                    select(RepositoryInstallation).where(
                        RepositoryInstallation.provider == "github",
                        RepositoryInstallation.provider_installation_id == provider_install_id,
                    )
                )
            ).scalar_one_or_none()
            if install is not None:
                delivery.organization_id = install.organization_id
                if action in ("deleted", "suspend"):
                    install.status = "revoked" if action == "deleted" else "suspended"
                    if action == "deleted":
                        install.revoked_at = _utcnow()
                elif action == "unsuspend":
                    install.status = "active"
        delivery.status = "processed"
        delivery.processed_at = _utcnow()
    elif x_github_event == "installation_repositories":
        action = str(payload.get("action", ""))
        if action == "removed":
            removed = payload.get("repositories_removed") or []
            now = _utcnow()
            for item in removed:
                if isinstance(item, dict) and item.get("id") is not None:
                    repo_rows = (
                        (
                            await db.execute(
                                select(Repository).where(
                                    Repository.provider == "github",
                                    Repository.provider_repo_id == str(item["id"]),
                                    Repository.deleted_at.is_(None),
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for repo in repo_rows:
                        delivery.organization_id = repo.organization_id
                        repo.deleted_at = now
        delivery.status = "processed"
        delivery.processed_at = _utcnow()
    else:
        delivery.status = "ignored"
        delivery.processed_at = _utcnow()

    await db.commit()
    return WebhookAckResponse(
        status=delivery.status,
        delivery_id=x_github_delivery,
        event_type=x_github_event,
        job_id=job_id,
    )
