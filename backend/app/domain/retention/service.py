"""Retention sweep (tombstoning), audit-age purge, and repository erasure."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.compression import retrieval_cache
from app.models.context import (
    Checkpoint,
    CheckpointEntityLink,
    ContextConflict,
    ContextEmbedding,
    ContextEntityLink,
    ContextRecord,
)
from app.models.graph import (
    ChangeSet,
    CodeEntity,
    DependencyEdge,
    ImpactAcknowledgement,
    ImpactResult,
    TaskEntityLink,
)
from app.models.identity import AuditEvent, RetentionPolicy

TOMBSTONE = "[tombstoned by retention policy]"


async def run_retention(db: AsyncSession, organization_id: UUID) -> dict[str, int]:
    """Tombstone expired contexts (ids/supersedes/verification kept) and purge old audit rows."""
    policy = (
        await db.execute(
            select(RetentionPolicy).where(RetentionPolicy.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    out = {"contexts_tombstoned": 0, "audit_purged": 0}
    if policy is None:
        return out
    now = datetime.now(UTC)
    repo_ids: set[UUID] = set()
    if policy.context_retention_days is not None:
        cutoff = now - timedelta(days=policy.context_retention_days)
        rows = (
            (
                await db.execute(
                    select(ContextRecord).where(
                        ContextRecord.organization_id == organization_id,
                        ContextRecord.deleted_at.is_(None),
                        ContextRecord.created_at < cutoff,
                    )
                )
            )
            .scalars()
            .all()
        )
        for rec in rows:
            rec.content = TOMBSTONE
            rec.title = TOMBSTONE
            rec.structured_payload = {}
            rec.deleted_at = now
            repo_ids.add(rec.repository_id)
        if rows:
            await db.execute(
                delete(ContextEmbedding).where(
                    ContextEmbedding.context_record_id.in_([r.id for r in rows])
                )
            )
        out["contexts_tombstoned"] = len(rows)
    if policy.audit_retention_days is not None:
        cutoff = now - timedelta(days=policy.audit_retention_days)
        res = await db.execute(
            delete(AuditEvent).where(
                AuditEvent.organization_id == organization_id, AuditEvent.created_at < cutoff
            )
        )
        out["audit_purged"] = int(getattr(res, "rowcount", 0) or 0)
    await db.commit()
    for rid in repo_ids:
        retrieval_cache.invalidate_repo(rid)
    return out


async def sweep_all(db: AsyncSession) -> None:
    for org_id in (await db.execute(select(RetentionPolicy.organization_id))).scalars().all():
        await run_retention(db, org_id)


async def erase_repository_data(db: AsyncSession, repository_id: UUID) -> None:
    """Hard-delete a repository's derived data (the erasure path); repo row itself is kept."""
    ctx_ids = select(ContextRecord.id).where(ContextRecord.repository_id == repository_id)
    cp_ids = select(Checkpoint.id).where(Checkpoint.repository_id == repository_id)
    await db.execute(
        delete(ContextEntityLink).where(ContextEntityLink.context_record_id.in_(ctx_ids))
    )
    await db.execute(
        delete(CheckpointEntityLink).where(CheckpointEntityLink.checkpoint_id.in_(cp_ids))
    )
    for model in (
        ContextEmbedding,
        ContextConflict,
        ImpactAcknowledgement,
        ImpactResult,
        ChangeSet,
        TaskEntityLink,
        DependencyEdge,
    ):
        await db.execute(delete(model).where(model.repository_id == repository_id))
    await db.execute(delete(ContextRecord).where(ContextRecord.repository_id == repository_id))
    await db.execute(delete(Checkpoint).where(Checkpoint.repository_id == repository_id))
    await db.execute(delete(CodeEntity).where(CodeEntity.repository_id == repository_id))
    await db.commit()
    retrieval_cache.invalidate_repo(repository_id)
