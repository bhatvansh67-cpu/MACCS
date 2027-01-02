from collections import Counter, deque
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ActorContext, require_org_admin, require_repo_access
from app.domain.context.service import visible_scope_clause
from app.domain.impact.service import evaluate_context_freshness_batch, list_impact_warnings
from app.domain.indexing.queue import enqueue_indexing_job
from app.intelligence.scip import EntitySpan, scip_to_edges
from app.models.context import (
    Checkpoint,
    CheckpointEntityLink,
    ContextConflict,
    ContextEntityLink,
    ContextRecord,
)
from app.models.enums import EdgeType, EntityType, FreshnessStatus, VerificationStatus
from app.models.graph import (
    Branch,
    ChangeSet,
    CodeEntity,
    DependencyEdge,
    ImpactResult,
    TaskEntityLink,
)
from app.models.identity import Repository
from app.models.ops import IndexingJob, RetrievalEvent
from app.schemas.common import Page
from app.schemas.indexing import BranchResponse, IndexingJobResponse, IndexRequest
from app.schemas.repositories import RepositoryCreate, RepositoryResponse
from app.workers.main import run_job_by_id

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
    background_tasks: BackgroundTasks,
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
    if (
        get_settings().env == "development"
        and repo.clone_url
        and repo.clone_url.startswith("local://")
    ):
        background_tasks.add_task(run_job_by_id, job.id)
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
                    visible_scope_clause(actor),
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


@router.post("/{repository_id}/scip")
async def ingest_scip(
    repository_id: UUID,
    document: dict[str, Any],
    commit_sha: str | None = Query(default=None, max_length=64),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> dict[str, Any]:
    """Additive SCIP reference edges (JSON from `scip print --json`); tree-sitter stays default."""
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
    target = commit_sha or repo.last_indexed_commit
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Repository not indexed"
        )
    ents = list(
        (
            await db.execute(
                select(CodeEntity).where(
                    CodeEntity.repository_id == repo.id, CodeEntity.commit_sha == target
                )
            )
        )
        .scalars()
        .all()
    )
    by_key = {e.stable_key: e for e in ents}
    spans = [
        EntitySpan(
            e.stable_key,
            e.file_path,
            e.entity_type == EntityType.FILE,
            e.start_line or 1,
            e.end_line or 1,
        )
        for e in ents
    ]
    edges, unmapped = scip_to_edges(document, spans)
    await db.execute(
        delete(DependencyEdge).where(
            DependencyEdge.repository_id == repo.id,
            DependencyEdge.commit_sha == target,
            DependencyEdge.evidence_source == "scip",
        )
    )
    for src_key, dst_key in sorted(edges):
        db.add(
            DependencyEdge(
                organization_id=repo.organization_id,
                repository_id=repo.id,
                commit_sha=target,
                source_entity_id=by_key[src_key].id,
                target_entity_id=by_key[dst_key].id,
                edge_type=EdgeType.REFERENCES,
                evidence_source="scip",
                confidence=1.0,
            )
        )
    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="repository.scip_ingested",
        resource_type="repository",
        resource_id=str(repo.id),
        metadata={"commit_sha": target, "edges": len(edges), "unmapped": unmapped},
    )
    await db.commit()
    return {"commit_sha": target, "edges_added": len(edges), "unmapped_occurrences": unmapped}


def _percentile(sorted_values: list[int], pct: float) -> int:
    if not sorted_values:
        return 0
    idx = min(len(sorted_values) - 1, max(0, int(round((len(sorted_values) - 1) * pct))))
    return int(sorted_values[idx])


@router.get("/{repository_id}/subgraph")
async def get_repository_subgraph(
    repository_id: UUID,
    branch: str | None = Query(default=None, max_length=255),
    commit_sha: str | None = Query(default=None, max_length=64),
    focus_key: str | None = Query(default=None, max_length=512),
    depth: int = Query(default=1, ge=1, le=3),
    entity_type: EntityType | None = None,
    only_changed: bool = False,
    max_nodes: int = Query(default=200, ge=10, le=500),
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

    effective_branch = branch or repo.default_branch
    branch_row = (
        await db.execute(
            select(Branch).where(Branch.repository_id == repo.id, Branch.name == effective_branch)
        )
    ).scalar_one_or_none()
    target_commit = commit_sha or (
        branch_row.last_indexed_commit_sha if branch_row else repo.last_indexed_commit
    )
    if not target_commit:
        return {
            "commit_sha": None,
            "branch": effective_branch,
            "nodes": [],
            "edges": [],
            "truncated": False,
            "total_entities": 0,
            "coverage": repo.index_coverage or {},
        }

    all_entities = list(
        (
            await db.execute(
                select(CodeEntity).where(
                    CodeEntity.organization_id == repo.organization_id,
                    CodeEntity.repository_id == repo.id,
                    CodeEntity.commit_sha == target_commit,
                )
            )
        )
        .scalars()
        .all()
    )
    total_entities = len(all_entities)
    if not all_entities:
        return {
            "commit_sha": target_commit,
            "branch": effective_branch,
            "nodes": [],
            "edges": [],
            "truncated": False,
            "total_entities": 0,
            "coverage": repo.index_coverage or {},
        }

    by_id = {e.id: e for e in all_entities}
    by_key = {e.stable_key: e for e in all_entities}

    all_edges = list(
        (
            await db.execute(
                select(DependencyEdge).where(
                    DependencyEdge.organization_id == repo.organization_id,
                    DependencyEdge.repository_id == repo.id,
                    DependencyEdge.commit_sha == target_commit,
                )
            )
        )
        .scalars()
        .all()
    )

    change_set = (
        await db.execute(
            select(ChangeSet).where(
                ChangeSet.organization_id == repo.organization_id,
                ChangeSet.repository_id == repo.id,
                ChangeSet.commit_sha == target_commit,
            )
        )
    ).scalar_one_or_none()
    changed_entity_ids = {str(x) for x in (change_set.changed_entity_ids if change_set else [])}
    changed_files = set(change_set.changed_file_paths if change_set else [])

    impact_by_eid: dict[UUID, str] = {}
    for ir in (
        (
            await db.execute(
                select(ImpactResult).where(
                    ImpactResult.organization_id == repo.organization_id,
                    ImpactResult.repository_id == repo.id,
                    ImpactResult.commit_sha == target_commit,
                )
            )
        )
        .scalars()
        .all()
    ):
        prev = impact_by_eid.get(ir.affected_entity_id)
        if prev != "high":
            impact_by_eid[ir.affected_entity_id] = ir.severity

    # Undirected BFS neighborhood when focus_key is requested.
    bfs_dist: dict[UUID, int] = {}
    if focus_key:
        seed = by_key.get(focus_key)
        if seed is None:
            return {
                "commit_sha": target_commit,
                "branch": effective_branch,
                "nodes": [],
                "edges": [],
                "truncated": False,
                "total_entities": total_entities,
                "coverage": repo.index_coverage or {},
            }
        adj: dict[UUID, set[UUID]] = {}
        for edge in all_edges:
            if edge.source_entity_id in by_id and edge.target_entity_id in by_id:
                adj.setdefault(edge.source_entity_id, set()).add(edge.target_entity_id)
                adj.setdefault(edge.target_entity_id, set()).add(edge.source_entity_id)
        bfs_dist[seed.id] = 0
        q: deque[UUID] = deque([seed.id])
        while q:
            cur = q.popleft()
            d = bfs_dist[cur]
            if d >= depth:
                continue
            for nxt in adj.get(cur, ()):
                if nxt not in bfs_dist:
                    bfs_dist[nxt] = d + 1
                    q.append(nxt)
        candidates = [by_id[eid] for eid in bfs_dist]
    else:
        candidates = list(all_entities)

    def _is_changed(ent: CodeEntity) -> bool:
        return str(ent.id) in changed_entity_ids or (
            change_set is not None
            and change_set.parent_sha is not None
            and ent.file_path in changed_files
        )

    filtered: list[CodeEntity] = []
    for ent in candidates:
        if entity_type is not None and ent.entity_type != entity_type:
            continue
        if only_changed and not _is_changed(ent):
            continue
        filtered.append(ent)

    filtered.sort(
        key=lambda e: (
            0 if (focus_key and e.stable_key == focus_key) else 1,
            bfs_dist.get(e.id, 0),
            0 if _is_changed(e) else 1,
            0 if impact_by_eid.get(e.id) == "high" else (1 if e.id in impact_by_eid else 2),
            0 if e.entity_type == EntityType.FILE else 1,
            e.file_path,
            e.stable_key,
        )
    )
    truncated = len(filtered) > max_nodes
    selected = filtered[:max_nodes]
    selected_ids = {e.id for e in selected}
    selected_keys = {e.stable_key for e in selected}

    tasks_by_key: dict[str, set[str]] = {}
    if selected_keys:
        for task_id_val, ent_key in (
            await db.execute(
                select(TaskEntityLink.task_id, CodeEntity.stable_key)
                .join(CodeEntity, CodeEntity.id == TaskEntityLink.entity_id)
                .where(
                    TaskEntityLink.organization_id == repo.organization_id,
                    TaskEntityLink.repository_id == repo.id,
                    CodeEntity.stable_key.in_(selected_keys),
                )
            )
        ).all():
            tasks_by_key.setdefault(ent_key, set()).add(task_id_val)

        for cp_task, ent_key in (
            await db.execute(
                select(Checkpoint.task_id, CodeEntity.stable_key)
                .join(CheckpointEntityLink, CheckpointEntityLink.checkpoint_id == Checkpoint.id)
                .join(CodeEntity, CodeEntity.id == CheckpointEntityLink.entity_id)
                .where(
                    Checkpoint.organization_id == repo.organization_id,
                    Checkpoint.repository_id == repo.id,
                    Checkpoint.deleted_at.is_(None),
                    Checkpoint.checkpoint_status == "active",
                    CodeEntity.stable_key.in_(selected_keys),
                )
            )
        ).all():
            tasks_by_key.setdefault(ent_key, set()).add(cp_task)

    ctx_count_by_key: Counter[str] = Counter()
    if selected_keys:
        for _ctx_id, ent_key in (
            await db.execute(
                select(ContextRecord.id, CodeEntity.stable_key)
                .join(ContextEntityLink, ContextEntityLink.context_record_id == ContextRecord.id)
                .join(CodeEntity, CodeEntity.id == ContextEntityLink.entity_id)
                .where(
                    ContextRecord.organization_id == repo.organization_id,
                    ContextRecord.repository_id == repo.id,
                    ContextRecord.deleted_at.is_(None),
                    visible_scope_clause(actor),
                    CodeEntity.stable_key.in_(selected_keys),
                )
                .distinct()
            )
        ).all():
            ctx_count_by_key[ent_key] += 1

    nodes_out: list[dict[str, Any]] = []
    for ent in selected:
        changed = _is_changed(ent)
        sev = impact_by_eid.get(ent.id)
        if changed:
            status_label = "changed"
        elif sev == "high":
            status_label = "high_impact"
        elif sev is not None:
            status_label = "warning_impact"
        else:
            status_label = "unchanged"
        nodes_out.append(
            {
                "id": ent.stable_key,
                "entity_id": str(ent.id),
                "label": ent.symbol_name or ent.file_path,
                "entity_type": ent.entity_type.value,
                "file_path": ent.file_path,
                "symbol_name": ent.symbol_name,
                "signature": ent.signature,
                "changed": changed,
                "impact_severity": sev,
                "task_ids": sorted(tasks_by_key.get(ent.stable_key, set())),
                "context_count": int(ctx_count_by_key.get(ent.stable_key, 0)),
                "status_label": status_label,
            }
        )

    edges_out: list[dict[str, Any]] = []
    for edge in all_edges:
        if edge.source_entity_id not in selected_ids or edge.target_entity_id not in selected_ids:
            continue
        src = by_id[edge.source_entity_id]
        dst = by_id[edge.target_entity_id]
        edges_out.append(
            {
                "id": str(edge.id),
                "source": src.stable_key,
                "target": dst.stable_key,
                "edge_type": edge.edge_type.value,
                "line_style": "dashed" if edge.edge_type == EdgeType.REEXPORTS else "solid",
                "confidence": edge.confidence,
            }
        )

    return {
        "commit_sha": target_commit,
        "branch": effective_branch,
        "nodes": nodes_out,
        "edges": edges_out,
        "truncated": truncated,
        "total_entities": total_entities,
        "coverage": repo.index_coverage or {},
    }


@router.get("/{repository_id}/analytics")
async def get_repository_analytics(
    repository_id: UUID,
    branch: str | None = Query(default=None, max_length=255),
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

    events = list(
        (
            await db.execute(
                select(RetrievalEvent).where(
                    RetrievalEvent.organization_id == repo.organization_id,
                    RetrievalEvent.repository_id == repo.id,
                )
            )
        )
        .scalars()
        .all()
    )
    total_requests = len(events)
    cache_hits = sum(1 for ev in events if ev.cache_hit)
    cache_hit_rate = round(cache_hits / total_requests, 4) if total_requests else 0.0
    total_estimated_tokens = sum(ev.estimated_tokens for ev in events)
    latencies = sorted(ev.latency_ms for ev in events)

    records = list(
        (
            await db.execute(
                select(ContextRecord).where(
                    ContextRecord.organization_id == repo.organization_id,
                    ContextRecord.repository_id == repo.id,
                    ContextRecord.deleted_at.is_(None),
                    visible_scope_clause(actor),
                )
            )
        )
        .scalars()
        .all()
    )
    freshness_map = await evaluate_context_freshness_batch(
        db, repository=repo, records=records, branch_name=branch, actor=actor
    )
    by_verification = {s.value: 0 for s in VerificationStatus}
    by_freshness = {f.value: 0 for f in FreshnessStatus}
    for r in records:
        by_verification[r.verification_status.value] = (
            by_verification.get(r.verification_status.value, 0) + 1
        )
        f_val = freshness_map.get(r.id, FreshnessStatus.UNKNOWN).value
        by_freshness[f_val] = by_freshness.get(f_val, 0) + 1

    open_conflicts = (
        await db.execute(
            select(func.count())
            .select_from(ContextConflict)
            .where(
                ContextConflict.organization_id == repo.organization_id,
                ContextConflict.repository_id == repo.id,
                ContextConflict.status == "open",
            )
        )
    ).scalar_one()

    unacked = await list_impact_warnings(
        db, actor=actor, repository=repo, branch_name=branch, unacknowledged_only=True
    )

    return {
        "repository_id": str(repo.id),
        "retrieval_summary": {
            "total_requests": total_requests,
            "cache_hits": cache_hits,
            "cache_hit_rate": cache_hit_rate,
            "total_estimated_tokens": total_estimated_tokens,
            "p50_latency_ms": _percentile(latencies, 0.50),
            "p95_latency_ms": _percentile(latencies, 0.95),
        },
        "context_health": {
            "total_records": len(records),
            "by_verification_status": by_verification,
            "by_freshness_status": by_freshness,
            "open_conflicts": int(open_conflicts),
            "unacknowledged_impacts": len(unacked),
        },
    }
