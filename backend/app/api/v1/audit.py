import csv
import io
import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin
from app.models.identity import AuditEvent

router = APIRouter(prefix="/audit", tags=["audit"])

_FIELDS = ("id", "created_at", "actor_type", "actor_id", "action", "resource_type", "resource_id")


async def _query(
    db: AsyncSession,
    actor: ActorContext,
    organization_id: UUID,
    action: str | None,
    actor_type: str | None,
    resource_type: str | None,
    since: datetime | None,
    until: datetime | None,
    limit: int,
    offset: int,
) -> list[AuditEvent]:
    if organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    require_org_admin(actor, organization_id)
    stmt = select(AuditEvent).where(AuditEvent.organization_id == organization_id)
    for col, val in (
        (AuditEvent.action, action),
        (AuditEvent.actor_type, actor_type),
        (AuditEvent.resource_type, resource_type),
    ):
        if val:
            stmt = stmt.where(col == val)
    if since:
        stmt = stmt.where(AuditEvent.created_at >= since)
    if until:
        stmt = stmt.where(AuditEvent.created_at <= until)
    stmt = stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id).limit(limit).offset(offset)
    return list((await db.execute(stmt)).scalars().all())


def _row(e: AuditEvent) -> dict[str, object]:
    d: dict[str, object] = {
        "id": str(e.id),
        "created_at": e.created_at.isoformat(),
        "actor_type": e.actor_type,
        "actor_id": str(e.actor_id) if e.actor_id else None,
        "action": e.action,
        "resource_type": e.resource_type,
        "resource_id": e.resource_id,
    }
    return d


@router.get("")
async def search_audit(
    organization_id: UUID,
    action: str | None = Query(default=None, max_length=120),
    actor_type: str | None = Query(default=None, max_length=32),
    resource_type: str | None = Query(default=None, max_length=64),
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[dict[str, object]]:
    rows = await _query(
        db, actor, organization_id, action, actor_type, resource_type, since, until, limit, offset
    )
    return [{**_row(e), "metadata": e.metadata_json} for e in rows]


@router.get("/export")
async def export_audit(
    organization_id: UUID,
    fmt: Literal["ndjson", "csv"] = "ndjson",
    action: str | None = Query(default=None, max_length=120),
    since: datetime | None = None,
    until: datetime | None = None,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Response:
    # ponytail: capped at 5000 rows per export, add cursor streaming if larger exports needed
    rows = await _query(db, actor, organization_id, action, None, None, since, until, 5000, 0)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=_FIELDS)
        w.writeheader()
        w.writerows(_row(e) for e in rows)
        return Response(buf.getvalue(), media_type="text/csv")
    body = "\n".join(json.dumps({**_row(e), "metadata": e.metadata_json}) for e in rows)
    return Response(body, media_type="application/x-ndjson")
