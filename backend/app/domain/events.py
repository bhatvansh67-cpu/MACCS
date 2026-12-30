"""Tenant-scoped in-process SSE event hub and HMAC-SHA256 webhook dispatcher."""

import asyncio
import hashlib
import hmac
import json
import logging
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ops import AgentSubscription

logger = logging.getLogger(__name__)


class RepoEventHub:
    """Bounded per-(org, repo) event hub (ponytail: swap Postgres LISTEN/NOTIFY if multi-node)."""

    def __init__(self, *, recent_limit: int = 32) -> None:
        self._recent_limit = recent_limit
        self._queues: dict[tuple[UUID, UUID], set[asyncio.Queue[dict[str, Any]]]] = {}
        self._recent: dict[tuple[UUID, UUID], deque[dict[str, Any]]] = {}

    def publish_local(
        self, organization_id: UUID, repository_id: UUID, event: dict[str, Any]
    ) -> None:
        key = (organization_id, repository_id)
        buf = self._recent.setdefault(key, deque(maxlen=self._recent_limit))
        buf.append(event)
        for q in list(self._queues.get(key, ())):
            if not q.full():
                q.put_nowait(event)

    def recent_events(self, organization_id: UUID, repository_id: UUID) -> list[dict[str, Any]]:
        return list(self._recent.get((organization_id, repository_id), ()))

    @contextmanager
    def subscribe(
        self, organization_id: UUID, repository_id: UUID
    ) -> Iterator[asyncio.Queue[dict[str, Any]]]:
        key = (organization_id, repository_id)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._queues.setdefault(key, set()).add(queue)
        try:
            yield queue
        finally:
            subs = self._queues.get(key)
            if subs is not None:
                subs.discard(queue)
                if not subs:
                    self._queues.pop(key, None)

    def clear(self) -> None:
        self._queues.clear()
        self._recent.clear()


event_hub = RepoEventHub()


def sign_webhook_payload(secret: str, body_bytes: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def deliver_webhook(callback_url: str, body_bytes: bytes, headers: dict[str, str]) -> int:
    async with httpx.AsyncClient(timeout=3.0) as client:
        resp = await client.post(callback_url, content=body_bytes, headers=headers)
        return resp.status_code


def format_sse(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def publish_repo_event(
    db: AsyncSession,
    *,
    organization_id: UUID,
    repository_id: UUID,
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    event: dict[str, Any] = {
        "id": str(uuid4()),
        "event_type": event_type,
        "organization_id": str(organization_id),
        "repository_id": str(repository_id),
        "timestamp": datetime.now(UTC).isoformat(),
        "payload": payload,
    }
    event_hub.publish_local(organization_id, repository_id, event)

    subs = (
        (
            await db.execute(
                select(AgentSubscription).where(
                    AgentSubscription.organization_id == organization_id,
                    AgentSubscription.repository_id == repository_id,
                    AgentSubscription.active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if not subs:
        return event

    body_bytes = json.dumps(event, separators=(",", ":")).encode("utf-8")
    for sub in subs:
        if sub.event_types and event_type not in sub.event_types:
            continue
        headers = {
            "Content-Type": "application/json",
            "X-MACCS-Event": event_type,
            "X-MACCS-Signature-256": sign_webhook_payload(sub.secret, body_bytes),
        }
        try:
            await deliver_webhook(sub.callback_url, body_bytes, headers)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Webhook delivery failed for subscription %s: %s", sub.id, exc)
    return event
