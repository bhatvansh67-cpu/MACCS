from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, record_audit
from app.core.database import get_db
from app.core.permissions import ActorContext, require_repo_access
from app.domain.context.service import (
    SecretDetectedError,
    create_context_conflict,
    create_context_record,
    is_context_visible,
    list_context_conflicts,
    resolve_context_conflict,
    retrieve_context_package,
    verify_or_dispute_context,
    visible_scope_clause,
)
from app.domain.impact.service import evaluate_context_freshness_batch
from app.models.context import ContextEntityLink, ContextRecord
from app.models.enums import ContextType, FreshnessStatus, VerificationStatus
from app.models.identity import Repository
from app.schemas.common import Page
from app.schemas.context import (
    ContextConflictCreate,
    ContextConflictResolveRequest,
    ContextConflictResponse,
    ContextCreate,
    ContextResponse,
    ContextRetrieveRequest,
    ContextRetrieveResponse,
    ContextVerifyRequest,
)

router = APIRouter(prefix="/contexts", tags=["contexts"])


async def _load_repo_for_actor(
    db: AsyncSession, actor: ActorContext, repository_id: UUID
) -> Repository:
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


@router.post("", response_model=ContextResponse, status_code=status.HTTP_201_CREATED)
async def publish_context(
    payload: ContextCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextResponse:
    repo = await _load_repo_for_actor(db, actor, payload.repository_id)
    try:
        record, linked_ids = await create_context_record(
            db,
            actor=actor,
            repository=repo,
            branch_name=payload.branch,
            context_type=payload.context_type,
            title=payload.title,
            content=payload.content,
            structured_payload=payload.structured_payload,
            source_type=payload.source_type,
            source_reference=payload.source_reference,
            requested_status=payload.verification_status,
            confidence=payload.confidence,
            valid_from_commit=payload.valid_from_commit,
            supersedes_id=payload.supersedes_id,
            scope=payload.scope,
            decision_rationale=payload.decision_rationale,
            rejected_alternatives=payload.rejected_alternatives,
            related_files=payload.related_files,
            related_symbols=payload.related_symbols,
        )
    except SecretDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="context.created",
        resource_type="context_record",
        resource_id=str(record.id),
        metadata={"repository_id": str(repo.id), "status": record.verification_status.value},
    )
    await db.commit()
    freshness = await evaluate_context_freshness_batch(
        db, repository=repo, records=[record], branch_name=payload.branch, actor=actor
    )
    resp = ContextResponse.model_validate(record)
    return resp.model_copy(
        update={
            "linked_entity_ids": linked_ids,
            "freshness_status": freshness.get(record.id, FreshnessStatus.UNKNOWN),
        }
    )


@router.get("", response_model=Page[ContextResponse])
async def list_contexts(
    repository_id: UUID,
    branch: str | None = Query(default=None, max_length=255),
    commit_sha: str | None = Query(default=None, max_length=64),
    context_type: ContextType | None = None,
    verification_status: VerificationStatus | None = None,
    scope: Literal["shared", "private"] | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Page[ContextResponse]:
    repo = await _load_repo_for_actor(db, actor, repository_id)
    require_repo_access(actor, repo.organization_id, repo.id, required_scope="context:read")

    base = select(ContextRecord).where(
        ContextRecord.organization_id == repo.organization_id,
        ContextRecord.repository_id == repo.id,
        ContextRecord.deleted_at.is_(None),
        visible_scope_clause(actor),
    )
    if context_type is not None:
        base = base.where(ContextRecord.context_type == context_type)
    if verification_status is not None:
        base = base.where(ContextRecord.verification_status == verification_status)
    if scope is not None:
        base = base.where(ContextRecord.scope == scope)

    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = list(
        (
            await db.execute(
                base.order_by(ContextRecord.created_at.desc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    freshness_map = await evaluate_context_freshness_batch(
        db,
        repository=repo,
        records=rows,
        branch_name=branch,
        target_commit=commit_sha,
        actor=actor,
    )
    return Page(
        items=[
            ContextResponse.model_validate(r).model_copy(
                update={"freshness_status": freshness_map.get(r.id, FreshnessStatus.UNKNOWN)}
            )
            for r in rows
        ],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/retrieve", response_model=ContextRetrieveResponse)
async def retrieve_context(
    payload: ContextRetrieveRequest,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextRetrieveResponse:
    repo = await _load_repo_for_actor(db, actor, payload.repository_id)
    result = await retrieve_context_package(
        db,
        actor=actor,
        repository=repo,
        branch_name=payload.branch,
        commit_sha=payload.commit_sha,
        task=payload.task,
        files=payload.files,
        symbols=payload.symbols,
        max_items=payload.max_items,
        token_budget=payload.token_budget,
        previous_package_version=payload.previous_package_version,
        compress=payload.compress,
        use_cache=payload.use_cache,
    )
    return ContextRetrieveResponse(**result)


@router.post(
    "/conflicts",
    response_model=ContextConflictResponse,
    status_code=status.HTTP_201_CREATED,
)
async def flag_context_conflict(
    payload: ContextConflictCreate,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextConflictResponse:
    repo = await _load_repo_for_actor(db, actor, payload.repository_id)
    try:
        conflict = await create_context_conflict(
            db,
            actor=actor,
            repository=repo,
            record_a_id=payload.record_a_id,
            record_b_id=payload.record_b_id,
            reason=payload.reason,
        )
    except SecretDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await record_audit(
        db,
        organization_id=repo.organization_id,
        actor=actor,
        action="context.conflict_created",
        resource_type="context_conflict",
        resource_id=str(conflict.id),
        metadata={
            "repository_id": str(repo.id),
            "record_a_id": str(conflict.record_a_id),
            "record_b_id": str(conflict.record_b_id),
        },
    )
    await db.commit()
    await db.refresh(conflict)
    return ContextConflictResponse.model_validate(conflict)


@router.get("/conflicts", response_model=list[ContextConflictResponse])
async def get_context_conflicts(
    repository_id: UUID,
    conflict_status: str | None = Query(default=None, alias="status", max_length=32),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[ContextConflictResponse]:
    repo = await _load_repo_for_actor(db, actor, repository_id)
    rows = await list_context_conflicts(
        db, actor=actor, repository=repo, status_filter=conflict_status
    )
    return [ContextConflictResponse.model_validate(r) for r in rows]


@router.post("/conflicts/{conflict_id}/resolve", response_model=ContextConflictResponse)
async def resolve_conflict(
    conflict_id: UUID,
    payload: ContextConflictResolveRequest,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextConflictResponse:
    try:
        conflict = await resolve_context_conflict(
            db,
            actor=actor,
            conflict_id=conflict_id,
            winning_record_id=payload.winning_record_id,
            resolution_note=payload.resolution_note,
        )
    except SecretDetectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await record_audit(
        db,
        organization_id=conflict.organization_id,
        actor=actor,
        action="context.conflict_resolved",
        resource_type="context_conflict",
        resource_id=str(conflict.id),
        metadata={
            "repository_id": str(conflict.repository_id),
            "winning_record_id": str(payload.winning_record_id)
            if payload.winning_record_id
            else None,
        },
    )
    await db.commit()
    await db.refresh(conflict)
    return ContextConflictResponse.model_validate(conflict)


@router.get("/{context_id}", response_model=ContextResponse)
async def get_context(
    context_id: UUID,
    branch: str | None = Query(default=None, max_length=255),
    commit_sha: str | None = Query(default=None, max_length=64),
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextResponse:
    record = (
        await db.execute(
            select(ContextRecord).where(
                ContextRecord.id == context_id, ContextRecord.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if (
        record is None
        or record.organization_id not in actor.org_roles
        or not is_context_visible(record, actor)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Context not found")
    require_repo_access(
        actor, record.organization_id, record.repository_id, required_scope="context:read"
    )
    linked = list(
        (
            await db.execute(
                select(ContextEntityLink.entity_id).where(
                    ContextEntityLink.context_record_id == record.id
                )
            )
        )
        .scalars()
        .all()
    )
    repo = await _load_repo_for_actor(db, actor, record.repository_id)
    freshness = await evaluate_context_freshness_batch(
        db,
        repository=repo,
        records=[record],
        branch_name=branch,
        target_commit=commit_sha,
        actor=actor,
    )
    resp = ContextResponse.model_validate(record)
    return resp.model_copy(
        update={
            "linked_entity_ids": linked,
            "freshness_status": freshness.get(record.id, FreshnessStatus.UNKNOWN),
        }
    )


@router.post("/{context_id}/verify", response_model=ContextResponse)
async def verify_context(
    context_id: UUID,
    payload: ContextVerifyRequest,
    actor: ActorContext = Depends(get_current_actor),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> ContextResponse:
    record = (
        await db.execute(
            select(ContextRecord).where(
                ContextRecord.id == context_id, ContextRecord.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if (
        record is None
        or record.organization_id not in actor.org_roles
        or not is_context_visible(record, actor)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Context not found")
    try:
        updated = await verify_or_dispute_context(
            db, actor=actor, record=record, new_status=payload.verification_status
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    await record_audit(
        db,
        organization_id=updated.organization_id,
        actor=actor,
        action="context.status_updated",
        resource_type="context_record",
        resource_id=str(updated.id),
        metadata={"verification_status": updated.verification_status.value},
    )
    await db.commit()
    await db.refresh(updated)
    repo = await _load_repo_for_actor(db, actor, updated.repository_id)
    freshness = await evaluate_context_freshness_batch(
        db, repository=repo, records=[updated], actor=actor
    )
    return ContextResponse.model_validate(updated).model_copy(
        update={"freshness_status": freshness.get(updated.id, FreshnessStatus.UNKNOWN)}
    )
