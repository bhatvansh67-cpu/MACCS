"""PostgreSQL-backed durable job queue with SKIP LOCKED and bounded exponential backoff."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import JobStatus
from app.models.ops import IndexingJob

BACKOFF_BASE_SECONDS = 5
BACKOFF_CAP_SECONDS = 300


def compute_backoff_seconds(attempts: int) -> int:
    return int(min(BACKOFF_CAP_SECONDS, BACKOFF_BASE_SECONDS * (2 ** max(0, attempts - 1))))


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def enqueue_indexing_job(
    db: AsyncSession,
    *,
    organization_id: UUID,
    repository_id: UUID,
    branch_name: str,
    commit_sha: str,
    job_type: str = "full_index",
    idempotency_key: str | None = None,
    payload: dict[str, Any] | None = None,
) -> tuple[IndexingJob, bool]:
    """Return (job, created). Idempotent on idempotency_key."""
    key = idempotency_key or f"{repository_id}:{branch_name}:{commit_sha}:{job_type}"
    existing = (
        await db.execute(select(IndexingJob).where(IndexingJob.idempotency_key == key))
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    job = IndexingJob(
        organization_id=organization_id,
        repository_id=repository_id,
        branch_name=branch_name,
        commit_sha=commit_sha,
        job_type=job_type,
        idempotency_key=key,
        status=JobStatus.PENDING,
        attempts=0,
        max_attempts=5,
        run_after=_utcnow(),
        payload_json=payload or {},
    )
    db.add(job)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        existing = (
            await db.execute(select(IndexingJob).where(IndexingJob.idempotency_key == key))
        ).scalar_one()
        return existing, False
    return job, True


async def claim_next_job(db: AsyncSession) -> IndexingJob | None:
    """Atomically claim the next runnable job (SKIP LOCKED on PostgreSQL)."""
    now = _utcnow()
    stmt = (
        select(IndexingJob)
        .where(
            IndexingJob.status == JobStatus.PENDING,
            or_(IndexingJob.run_after.is_(None), IndexingJob.run_after <= now),
        )
        .order_by(IndexingJob.created_at.asc())
        .limit(1)
    )
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        return None
    job.status = JobStatus.RUNNING
    job.attempts += 1
    await db.commit()
    await db.refresh(job)
    return job


async def mark_job_succeeded(db: AsyncSession, job_id: UUID) -> None:
    job = (await db.execute(select(IndexingJob).where(IndexingJob.id == job_id))).scalar_one()
    job.status = JobStatus.SUCCEEDED
    job.error_category = None
    job.error_message = None
    await db.commit()


async def mark_job_failed(
    db: AsyncSession,
    job_id: UUID,
    *,
    error_category: str,
    error_message: str,
    retryable: bool,
) -> None:
    job = (await db.execute(select(IndexingJob).where(IndexingJob.id == job_id))).scalar_one()
    job.error_category = error_category[:64]
    job.error_message = error_message[:2000]
    if not retryable or job.attempts >= job.max_attempts:
        job.status = JobStatus.DEAD_LETTER
    else:
        delay = compute_backoff_seconds(job.attempts)
        job.status = JobStatus.PENDING
        job.run_after = _utcnow() + timedelta(seconds=delay)
    await db.commit()
