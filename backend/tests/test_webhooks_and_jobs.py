import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import patch

from app.core.config import get_settings
from app.domain.indexing.queue import compute_backoff_seconds, enqueue_indexing_job
from app.domain.indexing.service import index_repository_snapshot
from app.integrations.github.client import GitHubClientError
from app.intelligence.snapshot import load_directory_snapshot
from app.models.enums import JobStatus
from app.models.graph import Branch, CodeEntity, DependencyEdge
from app.models.identity import Repository, RepositoryInstallation
from app.models.ops import IndexingJob, WebhookDelivery
from app.workers.main import process_one_job
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "sample_ts_repo"
WEBHOOK_SECRET = "test-webhook-secret-xyz"


def _sign(body: bytes, secret: str = WEBHOOK_SECRET) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def test_webhook_signature_size_and_100_pct_replay_idempotency(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _user, org, _sess = await create_user_with_org(
        db_session, username="wh-owner", org_slug="wh-org"
    )
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="777",
        owner="wh-org",
        name="web-app",
        full_name="wh-org/web-app",
        default_branch="main",
        index_coverage={},
    )
    install = RepositoryInstallation(
        organization_id=org.id,
        provider="github",
        provider_installation_id="9001",
        account_login="wh-org",
    )
    db_session.add_all([repo, install])
    await db_session.commit()
    repo_id = repo.id

    push_payload = json.dumps(
        {
            "ref": "refs/heads/main",
            "after": "a" * 40,
            "repository": {"id": 777},
        }
    ).encode("utf-8")

    with patch.dict("os.environ", {"GITHUB_WEBHOOK_SECRET": WEBHOOK_SECRET}):
        get_settings.cache_clear()
        try:
            # Missing / invalid signature rejected
            bad = await client.post(
                "/api/v1/webhooks/github",
                content=push_payload,
                headers={
                    "X-GitHub-Event": "push",
                    "X-GitHub-Delivery": "del-bad",
                    "X-Hub-Signature-256": "sha256=" + "0" * 64,
                },
            )
            assert bad.status_code == 401

            # Valid webhook enqueues exactly one job
            headers = {
                "X-GitHub-Event": "push",
                "X-GitHub-Delivery": "del-001",
                "X-Hub-Signature-256": _sign(push_payload),
            }
            first = await client.post(
                "/api/v1/webhooks/github", content=push_payload, headers=headers
            )
            assert first.status_code == 200
            assert first.json()["status"] == "processed"
            assert first.json()["job_id"] is not None

            # Replaying the same delivery ID returns duplicate and creates NO extra rows
            replay = await client.post(
                "/api/v1/webhooks/github", content=push_payload, headers=headers
            )
            assert replay.status_code == 200
            assert replay.json()["status"] == "duplicate"

            del_count = (
                await db_session.execute(
                    select(func.count())
                    .select_from(WebhookDelivery)
                    .where(WebhookDelivery.delivery_id == "del-001")
                )
            ).scalar_one()
            job_count = (
                await db_session.execute(
                    select(func.count())
                    .select_from(IndexingJob)
                    .where(IndexingJob.repository_id == repo_id)
                )
            ).scalar_one()
            assert del_count == 1
            assert job_count == 1

            # Installation deleted webhook revokes installation
            inst_body = json.dumps({"action": "deleted", "installation": {"id": 9001}}).encode(
                "utf-8"
            )
            inst_resp = await client.post(
                "/api/v1/webhooks/github",
                content=inst_body,
                headers={
                    "X-GitHub-Event": "installation",
                    "X-GitHub-Delivery": "del-inst-1",
                    "X-Hub-Signature-256": _sign(inst_body),
                },
            )
            assert inst_resp.status_code == 200
            await db_session.refresh(install)
            assert install.status == "revoked"
            assert install.revoked_at is not None

            # Oversized webhook returns 413
            with patch.dict("os.environ", {"GITHUB_WEBHOOK_MAX_BYTES": "16"}):
                get_settings.cache_clear()
                big = await client.post(
                    "/api/v1/webhooks/github",
                    content=push_payload,
                    headers=headers,
                )
                assert big.status_code == 413
        finally:
            get_settings.cache_clear()


async def test_manual_index_branches_jobs_and_idempotent_reindex(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    cookie_name = get_settings().session_cookie_name
    _user, org, sess = await create_user_with_org(
        db_session, username="idx-user", org_slug="idx-org"
    )
    client.cookies.set(cookie_name, sess)
    repo_resp = await client.post(
        "/api/v1/repositories",
        json={
            "organization_id": str(org.id),
            "provider_repo_id": "555",
            "owner": "idx-org",
            "name": "ts-app",
        },
    )
    repo_id = repo_resp.json()["id"]

    # Manual trigger is idempotent on Idempotency-Key
    j1 = await client.post(
        f"/api/v1/repositories/{repo_id}/index",
        json={"branch": "main", "commit_sha": "c1" * 20},
        headers={"Idempotency-Key": "manual-key-1"},
    )
    j2 = await client.post(
        f"/api/v1/repositories/{repo_id}/index",
        json={"branch": "main", "commit_sha": "c1" * 20},
        headers={"Idempotency-Key": "manual-key-1"},
    )
    assert j1.status_code == 202 and j2.status_code == 202
    assert j1.json()["id"] == j2.json()["id"]

    # Index fixture repo twice -> identical counts, no duplicates, watermark updated
    bundle = load_directory_snapshot(FIXTURE_REPO)
    repo = (
        await db_session.execute(select(Repository).where(Repository.full_name == "idx-org/ts-app"))
    ).scalar_one()
    sha = "b" * 40
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha=sha,
        bundle=bundle,
    )
    count_e1 = (await db_session.execute(select(func.count()).select_from(CodeEntity))).scalar_one()
    count_d1 = (
        await db_session.execute(select(func.count()).select_from(DependencyEdge))
    ).scalar_one()

    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha=sha,
        bundle=bundle,
    )
    count_e2 = (await db_session.execute(select(func.count()).select_from(CodeEntity))).scalar_one()
    count_d2 = (
        await db_session.execute(select(func.count()).select_from(DependencyEdge))
    ).scalar_one()
    assert count_e1 == count_e2 > 0
    assert count_d1 == count_d2 > 0

    branches = await client.get(f"/api/v1/repositories/{repo_id}/branches")
    assert branches.status_code == 200
    assert branches.json()[0]["last_indexed_commit_sha"] == sha
    assert branches.json()[0]["sync_status"] == "synced"

    jobs = await client.get(f"/api/v1/repositories/{repo_id}/jobs")
    assert jobs.status_code == 200
    assert len(jobs.json()) == 1


async def test_worker_retry_backoff_dead_letter_and_watermark_safety(
    db_session: AsyncSession,
) -> None:
    assert compute_backoff_seconds(1) == 5
    assert compute_backoff_seconds(2) == 10
    assert compute_backoff_seconds(10) == 300

    _user, org, _sess = await create_user_with_org(
        db_session, username="wk-user", org_slug="wk-org"
    )
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="888",
        owner="wk-org",
        name="wk-repo",
        full_name="wk-org/wk-repo",
        default_branch="main",
        index_coverage={},
    )
    db_session.add(repo)
    await db_session.flush()
    repo_id = repo.id
    job, _ = await enqueue_indexing_job(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="d" * 40,
    )
    await db_session.commit()

    # Transient error re-queues with backoff and leaves watermark NULL
    async def _transient(_db: AsyncSession, _job: IndexingJob) -> None:
        raise GitHubClientError("temporary 502", retryable=True)

    assert await process_one_job(db_session, handler=_transient) is True
    await db_session.refresh(job)
    await db_session.refresh(repo)
    assert job.status == JobStatus.PENDING
    assert job.attempts == 1
    assert repo.last_indexed_commit is None

    # Force runnable and raise permanent error -> dead_letter immediately
    job.run_after = None
    await db_session.commit()

    async def _permanent(_db: AsyncSession, _job: IndexingJob) -> None:
        raise GitHubClientError("403 forbidden", retryable=False)

    assert await process_one_job(db_session, handler=_permanent) is True
    await db_session.refresh(job)
    assert job.status == JobStatus.DEAD_LETTER
    assert job.error_category == "github_error"

    branch = (
        await db_session.execute(select(Branch).where(Branch.repository_id == repo_id))
    ).scalar_one_or_none()
    assert branch is None
