import asyncio
import logging
import signal
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import check_database, dispose_engine, get_session_factory
from app.core.logging import configure_logging
from app.domain.indexing.queue import claim_next_job, mark_job_failed, mark_job_succeeded
from app.domain.indexing.service import index_repository_snapshot
from app.domain.retention.service import sweep_all
from app.integrations.github.client import GitHubAppClient, GitHubClientError, load_private_key
from app.intelligence.snapshot import (
    SnapshotBundle,
    SnapshotSafetyError,
    load_directory_snapshot,
    load_tarball_snapshot,
)
from app.models.enums import JobStatus
from app.models.identity import Repository, RepositoryInstallation
from app.models.ops import IndexingJob

logger = logging.getLogger(__name__)

JobHandler = Callable[[AsyncSession, IndexingJob], Awaitable[None]]


def _resolve_local_repo_dir(clone_url: str, settings: Settings) -> Path:
    if settings.env != "development":
        raise GitHubClientError(
            "local:// repositories are only allowed when ENV=development", retryable=False
        )
    raw = clone_url.removeprefix("local://").strip()
    if len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        raw = raw[1:]  # normalize local:///C:/path on Windows
    candidate = Path(raw)
    if ".." in candidate.parts:
        raise SnapshotSafetyError("Path traversal forbidden in local:// URL")
    resolved = candidate.resolve()
    if not resolved.is_dir():
        raise GitHubClientError(
            f"Local repository directory not found: {resolved}", retryable=False
        )
    return resolved


async def default_indexing_handler(db: AsyncSession, job: IndexingJob) -> None:
    settings = get_settings()
    repo = (
        await db.execute(select(Repository).where(Repository.id == job.repository_id))
    ).scalar_one_or_none()
    if repo is None or repo.deleted_at is not None:
        raise GitHubClientError("Repository no longer exists", retryable=False)

    bundle: SnapshotBundle
    if repo.clone_url and repo.clone_url.startswith("local://"):
        local_dir = _resolve_local_repo_dir(repo.clone_url, settings)
        bundle = load_directory_snapshot(
            local_dir,
            max_file_bytes=settings.index_max_file_bytes,
            max_files=settings.index_max_files,
        )
    else:
        if repo.installation_id is None:
            raise GitHubClientError("Repository has no GitHub App installation", retryable=False)

        install = (
            await db.execute(
                select(RepositoryInstallation).where(
                    RepositoryInstallation.id == repo.installation_id,
                    RepositoryInstallation.revoked_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if install is None:
            raise GitHubClientError("GitHub installation is missing or revoked", retryable=False)

        pem = load_private_key(
            settings.github_app_private_key, settings.github_app_private_key_path
        )
        client = GitHubAppClient(
            app_id=settings.github_app_id,
            private_key_pem=pem,
            api_base_url=settings.github_api_base_url,
        )
        tarball = await client.download_tarball(
            installation_id=install.provider_installation_id,
            owner=repo.owner,
            repo=repo.name,
            ref=job.commit_sha,
            max_bytes=settings.index_max_archive_bytes,
        )
        bundle = load_tarball_snapshot(
            tarball,
            max_archive_bytes=settings.index_max_archive_bytes,
            max_file_bytes=settings.index_max_file_bytes,
            max_files=settings.index_max_files,
        )
    payload = job.payload_json or {}
    raw_parents = payload.get("parent_shas")
    parent_shas: list[str] = (
        [str(p) for p in raw_parents if p] if isinstance(raw_parents, list) else []
    )
    before_sha = str(payload["before_sha"]) if payload.get("before_sha") else None
    base_sha = str(payload["base_sha"]) if payload.get("base_sha") else None
    if before_sha and before_sha not in parent_shas:
        parent_shas.append(before_sha)
    baseline_sha = base_sha or before_sha
    commit_message = str(payload["commit_message"]) if payload.get("commit_message") else None
    await index_repository_snapshot(
        db,
        organization_id=job.organization_id,
        repository_id=job.repository_id,
        branch_name=job.branch_name,
        commit_sha=job.commit_sha,
        bundle=bundle,
        parent_shas=parent_shas or None,
        baseline_sha=baseline_sha,
        commit_message=commit_message,
    )


async def _execute_claimed_job(
    db: AsyncSession, job: IndexingJob, handler: JobHandler = default_indexing_handler
) -> None:
    job_id = job.id
    try:
        await handler(db, job)
    except SnapshotSafetyError as exc:
        await db.rollback()
        await mark_job_failed(
            db, job_id, error_category="snapshot_limit", error_message=str(exc), retryable=False
        )
    except GitHubClientError as exc:
        await db.rollback()
        await mark_job_failed(
            db,
            job_id,
            error_category="github_error",
            error_message=str(exc),
            retryable=exc.retryable,
        )
    except ValueError as exc:
        await db.rollback()
        await mark_job_failed(
            db, job_id, error_category="validation_error", error_message=str(exc), retryable=False
        )
    except Exception as exc:
        await db.rollback()
        logger.exception("worker_job_failed", extra={"job_id": str(job_id)})
        await mark_job_failed(
            db, job_id, error_category="unexpected_error", error_message=str(exc), retryable=True
        )
    else:
        await mark_job_succeeded(db, job_id)


async def process_one_job(db: AsyncSession, handler: JobHandler = default_indexing_handler) -> bool:
    """Claim and run a single indexing job. Returns True if a job was processed."""
    job = await claim_next_job(db)
    if job is None:
        return False
    await _execute_claimed_job(db, job, handler=handler)
    return True


async def run_job_by_id(job_id: UUID) -> None:
    """Run one pending job by ID (used by dev local:// BackgroundTasks)."""
    factory = get_session_factory()
    async with factory() as session:
        job = (
            await session.execute(select(IndexingJob).where(IndexingJob.id == job_id))
        ).scalar_one_or_none()
        if job is None or job.status != JobStatus.PENDING:
            return
        job.status = JobStatus.RUNNING
        job.attempts += 1
        await session.commit()
        await session.refresh(job)
        await _execute_claimed_job(session, job)


async def run_worker(poll_interval_seconds: float | None = None) -> None:
    settings = get_settings()
    interval = (
        poll_interval_seconds
        if poll_interval_seconds is not None
        else settings.worker_poll_interval_seconds
    )
    configure_logging(settings.log_level)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    logger.info("worker_starting", extra={"env": settings.env})
    if not await check_database():
        logger.warning("worker_database_not_ready_at_startup")

    factory = get_session_factory()
    last_sweep = 0.0
    while not stop_event.is_set():
        try:
            if time.monotonic() - last_sweep > 86400:  # daily retention sweep
                last_sweep = time.monotonic()
                try:
                    async with factory() as sweep_session:
                        await sweep_all(sweep_session)
                except Exception:
                    logger.exception("retention_sweep_failed")
            async with factory() as session:
                processed = await process_one_job(session)
            if not processed:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except TimeoutError:
            continue

    await dispose_engine()
    logger.info("worker_stopped")


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
