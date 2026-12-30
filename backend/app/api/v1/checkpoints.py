from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor
from app.core.database import get_db
from app.core.permissions import ActorContext
from app.domain.checkpoints.service import (
    get_latest_checkpoint,
    list_checkpoint_history,
    recover_checkpoint_summary,
    save_checkpoint,
)
from app.domain.context.service import SecretDetectedError
from app.models.identity import Repository
from app.schemas.checkpoints import (
    CheckpointCreate,
    CheckpointRecoverRequest,
    CheckpointRecoverResponse,
    CheckpointResponse,
)

router = APIRouter(prefix="/checkpoints", tags=["checkpoints"])


async def _load_repo(db: AsyncSession, actor: ActorContext, repository_id: UUID) -> Repository:
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id, Repository.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if repo is None or repo.organization_id not in actor.org_roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    return repo


@router.post("", response_model=CheckpointResponse, status_code=status.HTTP_201_CREATED)
async def create_checkpoint(
    payload: CheckpointCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> CheckpointResponse:
    repo = await _load_repo(db, actor, payload.repository_id)
    try:
        cp = await save_checkpoint(
            db,
            actor=actor,
            repository=repo,
            branch_name=payload.branch,
            commit_sha=payload.commit_sha,
            task_id=payload.task_id,
            task_title=payload.task_title,
            task_objective=payload.task_objective,
            working_tree_dirty=payload.working_tree_dirty,
            completed_work=payload.completed_work,
            modified_files=payload.modified_files,
            modified_symbols=payload.modified_symbols,
            decisions=payload.decisions,
            blockers=payload.blockers,
            unresolved_questions=payload.unresolved_questions,
            dependencies=payload.dependencies,
            next_steps=payload.next_steps,
            session_id=payload.session_id,
        )
    except SecretDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return CheckpointResponse.model_validate(cp)


@router.get("/latest", response_model=CheckpointResponse)
async def latest_checkpoint(
    repository_id: UUID,
    branch: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> CheckpointResponse:
    repo = await _load_repo(db, actor, repository_id)
    cp = await get_latest_checkpoint(
        db, actor=actor, repository=repo, branch_name=branch, task_id=task_id
    )
    if cp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Checkpoint not found")
    return CheckpointResponse.model_validate(cp)


@router.get("/history", response_model=list[CheckpointResponse])
async def checkpoint_history(
    repository_id: UUID,
    branch: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[CheckpointResponse]:
    repo = await _load_repo(db, actor, repository_id)
    rows = await list_checkpoint_history(
        db, actor=actor, repository=repo, branch_name=branch, task_id=task_id, limit=limit
    )
    return [CheckpointResponse.model_validate(cp) for cp in rows]


@router.post("/recover", response_model=CheckpointRecoverResponse)
async def recover_checkpoint(
    payload: CheckpointRecoverRequest,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> CheckpointRecoverResponse:
    repo = await _load_repo(db, actor, payload.repository_id)
    summary = await recover_checkpoint_summary(
        db,
        actor=actor,
        repository=repo,
        branch_name=payload.branch,
        task_id=payload.task_id,
        current_commit_sha=payload.current_commit_sha,
    )
    if summary is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Checkpoint not found")
    return CheckpointRecoverResponse(**summary)
