"""Checkpoint domain service: save, latest lookup, and recovery summary."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import ActorContext, require_repo_access
from app.domain.context.service import assert_no_secrets, resolve_branch
from app.domain.impact.service import UNTRUSTED_DATA_NOTICE, list_impact_warnings
from app.models.context import Checkpoint, CheckpointEntityLink
from app.models.enums import EntityType, FreshnessStatus
from app.models.graph import CodeEntity, TaskEntityLink
from app.models.identity import Repository


async def save_checkpoint(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None,
    commit_sha: str | None,
    task_id: str,
    task_title: str,
    task_objective: str,
    working_tree_dirty: bool = False,
    completed_work: list[str] | None = None,
    modified_files: list[str] | None = None,
    modified_symbols: list[str] | None = None,
    decisions: list[str] | None = None,
    blockers: list[str] | None = None,
    unresolved_questions: list[str] | None = None,
    dependencies: list[str] | None = None,
    next_steps: list[str] | None = None,
    session_id: UUID | None = None,
) -> Checkpoint:
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="checkpoint:write"
    )
    assert_no_secrets(
        task_title,
        task_objective,
        completed_work,
        decisions,
        blockers,
        unresolved_questions,
        next_steps,
    )

    branch = await resolve_branch(db, repository.id, branch_name or repository.default_branch)
    branch_id = branch.id if branch is not None else None
    effective_commit = commit_sha or (
        branch.last_indexed_commit_sha if branch else repository.last_indexed_commit
    )

    prior_stmt = (
        select(Checkpoint)
        .where(
            Checkpoint.organization_id == repository.organization_id,
            Checkpoint.repository_id == repository.id,
            Checkpoint.task_id == task_id,
            Checkpoint.deleted_at.is_(None),
        )
        .order_by(Checkpoint.created_at.desc())
        .limit(1)
    )
    if branch_id is not None:
        prior_stmt = prior_stmt.where(Checkpoint.branch_id == branch_id)
    prior = (await db.execute(prior_stmt)).scalar_one_or_none()
    if prior is not None:
        prior.checkpoint_status = "superseded"

    cp = Checkpoint(
        organization_id=repository.organization_id,
        repository_id=repository.id,
        branch_id=branch_id,
        commit_sha=effective_commit,
        task_id=task_id,
        working_tree_dirty=working_tree_dirty,
        developer_id=actor.user_id if actor.kind == "user" else None,
        agent_id=actor.agent_id if actor.kind == "agent" else None,
        session_id=session_id,
        task_title=task_title,
        task_objective=task_objective,
        completed_work=completed_work or [],
        modified_files=modified_files or [],
        modified_symbols=modified_symbols or [],
        decisions=decisions or [],
        blockers=blockers or [],
        unresolved_questions=unresolved_questions or [],
        dependencies=dependencies or [],
        next_steps=next_steps or [],
        checkpoint_status="active",
        supersedes_id=prior.id if prior is not None else None,
    )
    db.add(cp)
    await db.flush()

    # Replace prior TaskEntityLink rows for this task so dropped files never trigger stale warnings.
    await db.execute(
        delete(TaskEntityLink).where(
            TaskEntityLink.organization_id == repository.organization_id,
            TaskEntityLink.repository_id == repository.id,
            TaskEntityLink.task_id == task_id,
        )
    )

    # Link checkpoint & active task to matching indexed entities (supports Phase 4 impact mapping).
    clauses = []
    if modified_files:
        clauses.append(CodeEntity.file_path.in_(modified_files))
    if modified_symbols:
        clauses.append(CodeEntity.symbol_name.in_(modified_symbols))
    if clauses:
        ent_stmt = select(CodeEntity).where(
            CodeEntity.repository_id == repository.id, or_(*clauses)
        )
        if effective_commit:
            ent_stmt = ent_stmt.where(CodeEntity.commit_sha == effective_commit)
        for ent in (await db.execute(ent_stmt)).scalars().all():
            db.add(
                CheckpointEntityLink(
                    organization_id=repository.organization_id,
                    checkpoint_id=cp.id,
                    entity_id=ent.id,
                )
            )
            db.add(
                TaskEntityLink(
                    organization_id=repository.organization_id,
                    repository_id=repository.id,
                    entity_id=ent.id,
                    task_id=task_id,
                    agent_id=actor.agent_id if actor.kind == "agent" else None,
                    user_id=actor.user_id if actor.kind == "user" else None,
                )
            )

    await db.commit()
    await db.refresh(cp)
    return cp


async def get_latest_checkpoint(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None = None,
    task_id: str | None = None,
) -> Checkpoint | None:
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="checkpoint:read"
    )
    stmt = select(Checkpoint).where(
        Checkpoint.organization_id == repository.organization_id,
        Checkpoint.repository_id == repository.id,
        Checkpoint.deleted_at.is_(None),
    )
    if branch_name:
        branch = await resolve_branch(db, repository.id, branch_name)
        if branch is None:
            if branch_name == repository.default_branch:
                stmt = stmt.where(Checkpoint.branch_id.is_(None))
            else:
                return None
        else:
            stmt = stmt.where(Checkpoint.branch_id == branch.id)
    if task_id:
        stmt = stmt.where(Checkpoint.task_id == task_id)
    stmt = stmt.order_by(Checkpoint.created_at.desc()).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_checkpoint_history(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None = None,
    task_id: str | None = None,
    limit: int = 50,
) -> list[Checkpoint]:
    """Return ordered checkpoint supersession history (newest active -> superseded ancestors)."""
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="checkpoint:read"
    )
    stmt = select(Checkpoint).where(
        Checkpoint.organization_id == repository.organization_id,
        Checkpoint.repository_id == repository.id,
        Checkpoint.deleted_at.is_(None),
    )
    if branch_name:
        branch = await resolve_branch(db, repository.id, branch_name)
        if branch is None:
            if branch_name == repository.default_branch:
                stmt = stmt.where(Checkpoint.branch_id.is_(None))
            else:
                return []
        else:
            stmt = stmt.where(Checkpoint.branch_id == branch.id)
    if task_id:
        stmt = stmt.where(Checkpoint.task_id == task_id)
    rows = list(
        (await db.execute(stmt.order_by(Checkpoint.created_at.desc()).limit(limit))).scalars().all()
    )
    if len(rows) <= 1:
        return rows
    # Deterministic chain walk: start from heads (not superseded by any loaded checkpoint)
    # so microsecond timestamp ties on SQLite never invert supersedes_id order.
    by_id = {cp.id: cp for cp in rows}
    superseded_set = {cp.supersedes_id for cp in rows if cp.supersedes_id in by_id}
    heads = [cp for cp in rows if cp.id not in superseded_set]
    ordered: list[Checkpoint] = []
    seen: set[UUID] = set()
    for head in heads:
        cur: Checkpoint | None = head
        while cur is not None and cur.id not in seen:
            seen.add(cur.id)
            ordered.append(cur)
            cur = by_id.get(cur.supersedes_id) if cur.supersedes_id else None
    for cp in rows:
        if cp.id not in seen:
            ordered.append(cp)
    return ordered


async def recover_checkpoint_summary(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None = None,
    task_id: str | None = None,
    current_commit_sha: str | None = None,
) -> dict[str, Any] | None:
    cp = await get_latest_checkpoint(
        db, actor=actor, repository=repository, branch_name=branch_name, task_id=task_id
    )
    if cp is None:
        return None
    branch = await resolve_branch(db, repository.id, branch_name or repository.default_branch)
    latest_commit = current_commit_sha or (
        branch.last_indexed_commit_sha if branch else repository.last_indexed_commit
    )

    commit_drift = bool(cp.commit_sha and latest_commit and cp.commit_sha != latest_commit)

    linked_entities = list(
        (
            await db.execute(
                select(CodeEntity)
                .join(CheckpointEntityLink, CheckpointEntityLink.entity_id == CodeEntity.id)
                .where(
                    CheckpointEntityLink.organization_id == repository.organization_id,
                    CheckpointEntityLink.checkpoint_id == cp.id,
                )
            )
        )
        .scalars()
        .all()
    )
    cp_stable_keys: set[str] = {e.stable_key for e in linked_entities}
    for fpath in cp.modified_files or []:
        cp_stable_keys.add(f"file:{fpath}")

    impact_warnings = (
        await list_impact_warnings(
            db,
            actor=actor,
            repository=repository,
            branch_name=branch_name,
            commit_sha=latest_commit,
            task_id=cp.task_id,
            unacknowledged_only=True,
            related_stable_keys=cp_stable_keys,
        )
        if cp_stable_keys
        else []
    )

    # Evaluate checkpoint freshness relative to latest_commit.
    cp_freshness = FreshnessStatus.UNKNOWN
    if latest_commit and linked_entities:
        has_any = (
            await db.execute(
                select(CodeEntity.id)
                .where(
                    CodeEntity.repository_id == repository.id,
                    CodeEntity.commit_sha == latest_commit,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if has_any is not None:
            target_by_key = {
                e.stable_key: e
                for e in (
                    await db.execute(
                        select(CodeEntity).where(
                            CodeEntity.repository_id == repository.id,
                            CodeEntity.commit_sha == latest_commit,
                            CodeEntity.stable_key.in_({e.stable_key for e in linked_entities}),
                        )
                    )
                )
                .scalars()
                .all()
            }
            if any(
                (t := target_by_key.get(e.stable_key)) is None
                or (e.entity_type != EntityType.FILE and e.signature != t.signature)
                for e in linked_entities
            ):
                cp_freshness = FreshnessStatus.INVALIDATED
            elif impact_warnings or commit_drift or cp.working_tree_dirty:
                cp_freshness = FreshnessStatus.NEEDS_REVALIDATION
            else:
                cp_freshness = FreshnessStatus.CURRENT
    elif impact_warnings or commit_drift or cp.working_tree_dirty:
        cp_freshness = FreshnessStatus.NEEDS_REVALIDATION

    warnings: list[str] = []
    if commit_drift:
        warnings.append(
            f"Repository moved from checkpoint commit {cp.commit_sha} to {latest_commit}; "
            "revalidate modified files and assumptions before proceeding."
        )
    if cp.working_tree_dirty:
        warnings.append(
            "Checkpoint was saved with uncommitted local edits (working_tree_dirty=true); "
            "verify local working tree state before continuing."
        )
    if impact_warnings:
        warnings.append(
            f"{len(impact_warnings)} unacknowledged impact warning(s) affect this checkpoint's "
            "files or symbols."
        )

    return {
        "checkpoint": {
            "id": str(cp.id),
            "task_id": cp.task_id,
            "task_title": cp.task_title,
            "task_objective": cp.task_objective,
            "commit_sha": cp.commit_sha,
            "working_tree_dirty": cp.working_tree_dirty,
            "completed_work": cp.completed_work,
            "modified_files": cp.modified_files,
            "modified_symbols": cp.modified_symbols,
            "decisions": cp.decisions,
            "blockers": cp.blockers,
            "unresolved_questions": cp.unresolved_questions,
            "dependencies": cp.dependencies,
            "next_steps": cp.next_steps,
            "checkpoint_status": cp.checkpoint_status,
            "supersedes_id": str(cp.supersedes_id) if cp.supersedes_id else None,
            "created_at": cp.created_at.isoformat(),
        },
        "current_commit_sha": latest_commit,
        "commit_drift": commit_drift,
        "needs_revalidation": (
            commit_drift
            or cp.working_tree_dirty
            or bool(impact_warnings)
            or cp_freshness in (FreshnessStatus.INVALIDATED, FreshnessStatus.NEEDS_REVALIDATION)
        ),
        "freshness_status": cp_freshness.value,
        "warnings": warnings,
        "impact_warnings": impact_warnings,
        "untrusted_data": True,
        "trust_notice": UNTRUSTED_DATA_NOTICE,
    }
