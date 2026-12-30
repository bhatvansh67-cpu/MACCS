from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin, require_repo_access
from app.domain.indexing.queue import enqueue_indexing_job
from app.models.context import Checkpoint, ContextRecord
from app.models.graph import Branch, CodeEntity, DependencyEdge
from app.models.identity import Repository
from app.models.ops import IndexingJob
from app.schemas.common import Page
from app.schemas.indexing import BranchResponse, IndexingJobResponse, IndexRequest
from app.schemas.repositories import RepositoryCreate, RepositoryResponse

router = APIRouter(prefix="/repositories", tags=["repositories"])


@router.post("", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def create_repository(
    payload: RepositoryCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    require_org_admin(actor, payload.organization_id)
    existing = (
        await db.execute(
            select(Repository).where(
                Repository.organization_id == payload.organization_id,
                Repository.provider == "github",
                Repository.provider_repo_id == payload.provider_repo_id,
                Repository.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Repository already registered"
        )

    repo = Repository(
        organization_id=payload.organization_id,
        provider="github",
        provider_repo_id=payload.provider_repo_id,
        owner=payload.owner,
        name=payload.name,
        full_name=f"{payload.owner}/{payload.name}",
        clone_url=payload.clone_url,
        default_branch=payload.default_branch,
        visibility=payload.visibility,
        index_status="pending",
        index_coverage={},
    )
    db.add(repo)
    await db.flush()
    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="repository.registered",
        resource_type="repository",
        resource_id=str(repo.id),
        metadata={"full_name": repo.full_name},
    )
    await db.commit()
    await db.refresh(repo)
    return RepositoryResponse.model_validate(repo)


@router.get("", response_model=Page[RepositoryResponse])
async def list_repositories(
    organization_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Page[RepositoryResponse]:
    org_ids = actor.member_org_ids()
    if organization_id is not None:
        if organization_id not in org_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this organization"
            )
        org_ids = frozenset({organization_id})
    if not org_ids:
        return Page(items=[], total=0, limit=limit, offset=offset)

    base = select(Repository).where(
        Repository.organization_id.in_(org_ids),
        Repository.deleted_at.is_(None),
    )
    if actor.kind == "agent" and actor.allowed_repository_ids is not None:
        if not actor.allowed_repository_ids:
            return Page(items=[], total=0, limit=limit, offset=offset)
        base = base.where(Repository.id.in_(actor.allowed_repository_ids))

    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        (await db.execute(base.order_by(Repository.created_at.desc()).limit(limit).offset(offset)))
        .scalars()
        .all()
    )
    return Page(
        items=[RepositoryResponse.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/{repository_id}", response_model=RepositoryResponse)
async def get_repository(
    repository_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> RepositoryResponse:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    # Return 404 for missing or foreign-tenant repos to avoid existence leaks.
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")
    return RepositoryResponse.model_validate(repo)


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_repository(
    repository_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_org_admin(actor, repo.organization_id)
    repo.deleted_at = datetime.now(UTC)
    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="repository.revoked",
        resource_type="repository",
        resource_id=str(repo.id),
    )
    await db.commit()


@router.post(
    "/{repository_id}/index",
    response_model=IndexingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_repository_index(
    repository_id: UUID,
    payload: IndexRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> IndexingJobResponse:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    if actor.kind == "user":
        require_org_admin(actor, repo.organization_id)
    else:
        require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:index")

    branch = payload.branch if payload and payload.branch else repo.default_branch
    commit_sha = payload.commit_sha if payload and payload.commit_sha else "HEAD"
    job, created = await enqueue_indexing_job(
        db,
        organization_id=repo.organization_id,
        repository_id=repo.id,
        branch_name=branch,
        commit_sha=commit_sha,
        job_type="full_index",
        idempotency_key=idempotency_key,
        payload={"trigger": "manual"},
    )
    if created:
        await record_audit(
            db,
            organization_id=repo.organization_id,
            actor=actor,
            action="repository.index_requested",
            resource_type="indexing_job",
            resource_id=str(job.id),
            metadata={"repository_id": str(repo.id), "branch": branch, "commit_sha": commit_sha},
        )
    await db.commit()
    await db.refresh(job)
    return IndexingJobResponse.model_validate(job)


@router.get("/{repository_id}/branches", response_model=list[BranchResponse])
async def list_repository_branches(
    repository_id: UUID,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[BranchResponse]:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")
    rows = (
        (
            await db.execute(
                select(Branch).where(Branch.repository_id == repo.id).order_by(Branch.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [BranchResponse.model_validate(r) for r in rows]


@router.get("/{repository_id}/jobs", response_model=list[IndexingJobResponse])
async def list_repository_jobs(
    repository_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[IndexingJobResponse]:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")
    rows = (
        (
            await db.execute(
                select(IndexingJob)
                .where(IndexingJob.repository_id == repo.id)
                .order_by(IndexingJob.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [IndexingJobResponse.model_validate(r) for r in rows]


@router.get("/{repository_id}/symbols")
async def search_repository_symbols(
    repository_id: UUID,
    q: str | None = Query(default=None, max_length=200),
    file_path: str | None = Query(default=None, max_length=1024),
    commit_sha: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[dict[str, Any]]:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")

    target_commit = commit_sha or repo.last_indexed_commit
    stmt = select(CodeEntity).where(
        CodeEntity.organization_id == repo.organization_id,
        CodeEntity.repository_id == repo.id,
    )
    if target_commit:
        stmt = stmt.where(CodeEntity.commit_sha == target_commit)
    if file_path:
        stmt = stmt.where(CodeEntity.file_path == file_path)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(CodeEntity.symbol_name.ilike(pattern), CodeEntity.file_path.ilike(pattern))
        )
    rows = (
        (await db.execute(stmt.order_by(CodeEntity.file_path.asc()).limit(limit))).scalars().all()
    )
    return [
        {
            "id": str(e.id),
            "stable_key": e.stable_key,
            "entity_type": e.entity_type.value,
            "language": e.language,
            "file_path": e.file_path,
            "symbol_name": e.symbol_name,
            "start_line": e.start_line,
            "end_line": e.end_line,
            "signature": e.signature,
            "commit_sha": e.commit_sha,
        }
        for e in rows
    ]


@router.get("/{repository_id}/dependencies")
async def get_repository_dependencies(
    repository_id: UUID,
    file_path: str | None = Query(default=None, max_length=1024),
    symbol: str | None = Query(default=None, max_length=512),
    commit_sha: str | None = Query(default=None, max_length=64),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")

    target_commit = commit_sha or repo.last_indexed_commit
    ent_stmt = select(CodeEntity).where(
        CodeEntity.organization_id == repo.organization_id,
        CodeEntity.repository_id == repo.id,
    )
    if target_commit:
        ent_stmt = ent_stmt.where(CodeEntity.commit_sha == target_commit)
    all_entities = {e.id: e for e in (await db.execute(ent_stmt)).scalars().all()}

    seed_ids = {
        eid
        for eid, e in all_entities.items()
        if (file_path and e.file_path == file_path) or (symbol and e.symbol_name == symbol)
    }
    if not file_path and not symbol:
        seed_ids = set(all_entities.keys())

    edge_stmt = select(DependencyEdge).where(
        DependencyEdge.organization_id == repo.organization_id,
        DependencyEdge.repository_id == repo.id,
    )
    if target_commit:
        edge_stmt = edge_stmt.where(DependencyEdge.commit_sha == target_commit)
    edges = (await db.execute(edge_stmt)).scalars().all()

    outgoing = []
    incoming = []
    for edge in edges:
        src = all_entities.get(edge.source_entity_id)
        dst = all_entities.get(edge.target_entity_id)
        if src is None or dst is None:
            continue
        item = {
            "source": src.stable_key,
            "target": dst.stable_key,
            "edge_type": edge.edge_type.value,
            "evidence_source": edge.evidence_source,
            "confidence": edge.confidence,
        }
        if edge.source_entity_id in seed_ids:
            outgoing.append(item)
        if edge.target_entity_id in seed_ids:
            incoming.append(item)
    return {"commit_sha": target_commit, "outgoing": outgoing[:100], "incoming": incoming[:100]}


@router.get("/{repository_id}/activity")
async def get_repository_activity(
    repository_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="repo:read")

    contexts = (
        (
            await db.execute(
                select(ContextRecord)
                .where(
                    ContextRecord.organization_id == repo.organization_id,
                    ContextRecord.repository_id == repo.id,
                    ContextRecord.deleted_at.is_(None),
                )
                .order_by(ContextRecord.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    checkpoints = (
        (
            await db.execute(
                select(Checkpoint)
                .where(
                    Checkpoint.organization_id == repo.organization_id,
                    Checkpoint.repository_id == repo.id,
                    Checkpoint.deleted_at.is_(None),
                )
                .order_by(Checkpoint.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return {
        "recent_contexts": [
            {
                "id": str(c.id),
                "title": c.title,
                "context_type": c.context_type.value,
                "verification_status": c.verification_status.value,
                "created_at": c.created_at.isoformat(),
            }
            for c in contexts
        ],
        "recent_checkpoints": [
            {
                "id": str(cp.id),
                "task_id": cp.task_id,
                "task_title": cp.task_title,
                "working_tree_dirty": cp.working_tree_dirty,
                "checkpoint_status": cp.checkpoint_status,
                "created_at": cp.created_at.isoformat(),
            }
            for cp in checkpoints
        ],
    }
