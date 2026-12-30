"""Shared context domain service: secret scanning, verification rules, history, and retrieval."""

import json
import re
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_var
from app.core.permissions import ActorContext, require_org_member, require_repo_access
from app.domain.impact.service import (
    UNTRUSTED_DATA_NOTICE,
    evaluate_context_freshness_batch,
    list_impact_warnings,
)
from app.intelligence.snapshot import scan_for_secrets
from app.intelligence.token_estimator import ESTIMATION_METHOD, estimate_tokens
from app.models.context import ContextEntityLink, ContextRecord
from app.models.enums import ContextType, FreshnessStatus, SourceType, VerificationStatus
from app.models.graph import Branch, CodeEntity
from app.models.identity import Repository
from app.models.ops import RetrievalEvent


class SecretDetectedError(ValueError):
    """Raised when a user/agent payload contains a hardcoded secret."""


def assert_no_secrets(*values: Any) -> None:
    """Recursively scan strings, lists, and dicts for hardcoded secrets (NFR-002)."""
    for value in values:
        if value is None:
            continue
        blob = value if isinstance(value, str) else json.dumps(value, default=str)
        hit = scan_for_secrets(blob.encode("utf-8"))
        if hit is not None:
            raise SecretDetectedError(f"Payload rejected: detected secret ({hit})")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def compute_baseline_freshness(record: ContextRecord, target_commit: str | None) -> FreshnessStatus:
    """Baseline freshness evaluation (full dependency-diff traversal arrives in Phase 4)."""
    if record.invalidated_by_commit:
        return FreshnessStatus.INVALIDATED
    if target_commit and record.valid_from_commit:
        return (
            FreshnessStatus.CURRENT
            if record.valid_from_commit == target_commit
            else FreshnessStatus.UNKNOWN
        )
    return FreshnessStatus.UNKNOWN


async def resolve_branch(
    db: AsyncSession, repository_id: UUID, branch_name: str | None
) -> Branch | None:
    if not branch_name:
        return None
    return (
        await db.execute(
            select(Branch).where(Branch.repository_id == repository_id, Branch.name == branch_name)
        )
    ).scalar_one_or_none()


async def _find_matching_entities(
    db: AsyncSession,
    *,
    repository_id: UUID,
    commit_sha: str | None,
    files: list[str],
    symbols: list[str],
) -> list[CodeEntity]:
    if not files and not symbols:
        return []
    clauses = []
    if files:
        clauses.append(CodeEntity.file_path.in_(files))
    if symbols:
        clauses.append(CodeEntity.symbol_name.in_(symbols))
    stmt = select(CodeEntity).where(CodeEntity.repository_id == repository_id, or_(*clauses))
    if commit_sha:
        stmt = stmt.where(CodeEntity.commit_sha == commit_sha)
    return list((await db.execute(stmt)).scalars().all())


async def create_context_record(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None,
    context_type: ContextType,
    title: str,
    content: str,
    structured_payload: dict[str, Any],
    source_type: SourceType,
    source_reference: str,
    requested_status: VerificationStatus | None = None,
    confidence: float | None = None,
    valid_from_commit: str | None = None,
    supersedes_id: UUID | None = None,
    related_files: list[str] | None = None,
    related_symbols: list[str] | None = None,
) -> tuple[ContextRecord, list[UUID]]:
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="context:write"
    )
    assert_no_secrets(title, content, structured_payload, source_reference)

    # Strict TRD §5.4 guard: agents may never self-mark context as verified or conflicted.
    if actor.kind == "agent":
        if requested_status in (VerificationStatus.PROPOSED, VerificationStatus.UNVERIFIED):
            status = requested_status
        else:
            status = VerificationStatus.UNVERIFIED
    else:
        status = requested_status or VerificationStatus.PROPOSED

    branch = await resolve_branch(db, repository.id, branch_name)
    branch_id = branch.id if branch is not None else None
    commit_basis = valid_from_commit or (
        branch.last_indexed_commit_sha if branch else repository.last_indexed_commit
    )

    if supersedes_id is not None:
        prior = (
            await db.execute(
                select(ContextRecord).where(
                    ContextRecord.id == supersedes_id,
                    ContextRecord.repository_id == repository.id,
                    ContextRecord.organization_id == repository.organization_id,
                )
            )
        ).scalar_one_or_none()
        if prior is None:
            raise ValueError("supersedes_id not found in this repository")

    record = ContextRecord(
        organization_id=repository.organization_id,
        repository_id=repository.id,
        branch_id=branch_id,
        context_type=context_type,
        title=title,
        content=content,
        structured_payload=structured_payload,
        source_type=source_type,
        source_reference=source_reference,
        verification_status=status,
        confidence=confidence,
        valid_from_commit=commit_basis,
        supersedes_id=supersedes_id,
        scope="shared",
        created_by_user_id=actor.user_id if actor.kind == "user" else None,
        created_by_agent_id=actor.agent_id if actor.kind == "agent" else None,
    )
    db.add(record)
    await db.flush()

    entities = await _find_matching_entities(
        db,
        repository_id=repository.id,
        commit_sha=commit_basis,
        files=related_files or [],
        symbols=related_symbols or [],
    )
    linked_ids: list[UUID] = []
    for ent in entities:
        db.add(
            ContextEntityLink(
                organization_id=repository.organization_id,
                context_record_id=record.id,
                entity_id=ent.id,
            )
        )
        linked_ids.append(ent.id)

    await db.commit()
    await db.refresh(record)
    return record, linked_ids


async def verify_or_dispute_context(
    db: AsyncSession,
    *,
    actor: ActorContext,
    record: ContextRecord,
    new_status: VerificationStatus,
) -> ContextRecord:
    """Human-only status transition; preserves history rather than overwriting claims."""
    require_org_member(actor, record.organization_id)
    if actor.kind != "user":
        raise PermissionError("Only human organization members may verify or dispute context")
    record.verification_status = new_status
    await db.commit()
    await db.refresh(record)
    return record


def _tokenize_query(query: str) -> list[str]:
    return [tok for tok in re.findall(r"[A-Za-z0-9_./-]+", query.lower()) if len(tok) >= 2]


async def retrieve_context_package(
    db: AsyncSession,
    *,
    actor: ActorContext,
    repository: Repository,
    branch_name: str | None,
    commit_sha: str | None,
    task: str,
    files: list[str],
    symbols: list[str],
    max_items: int = 20,
) -> dict[str, Any]:
    """Exact file/symbol + Postgres FTS (SQLite LIKE fallback) bounded context package."""
    started = time.perf_counter()
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="context:read"
    )

    branch = await resolve_branch(db, repository.id, branch_name or repository.default_branch)
    target_commit = commit_sha or (
        branch.last_indexed_commit_sha if branch else repository.last_indexed_commit
    )

    # Branch isolation: include records on target branch OR repo-wide records (branch_id IS NULL).
    base = select(ContextRecord).where(
        ContextRecord.organization_id == repository.organization_id,
        ContextRecord.repository_id == repository.id,
        ContextRecord.deleted_at.is_(None),
    )
    if branch is not None:
        base = base.where(
            or_(ContextRecord.branch_id == branch.id, ContextRecord.branch_id.is_(None))
        )
    elif branch_name:
        # Unknown branch: only repo-wide records apply (never leak another branch's context).
        base = base.where(ContextRecord.branch_id.is_(None))

    all_candidates = list((await db.execute(base)).scalars().all())
    candidate_count = len(all_candidates)

    # 1. Exact file/symbol linked record IDs across commits via stable_key.
    matched_entities = await _find_matching_entities(
        db,
        repository_id=repository.id,
        commit_sha=target_commit,
        files=files,
        symbols=symbols,
    )
    target_stable_keys = [e.stable_key for e in matched_entities]
    exact_record_ids: set[UUID] = set()
    if target_stable_keys:
        links = (
            (
                await db.execute(
                    select(ContextEntityLink.context_record_id)
                    .join(CodeEntity, CodeEntity.id == ContextEntityLink.entity_id)
                    .where(
                        ContextEntityLink.organization_id == repository.organization_id,
                        CodeEntity.repository_id == repository.id,
                        CodeEntity.stable_key.in_(target_stable_keys),
                    )
                )
            )
            .scalars()
            .all()
        )
        exact_record_ids = set(links)

    # 2. Full-text search scores.
    fts_scores: dict[UUID, float] = {}
    bind = db.get_bind()
    if bind.dialect.name == "postgresql" and task.strip():
        ts_query = func.plainto_tsquery("english", task)
        rows = (
            await db.execute(
                select(
                    ContextRecord.id,
                    func.ts_rank_cd(text("context_records.search_vector"), ts_query),
                ).where(
                    ContextRecord.organization_id == repository.organization_id,
                    ContextRecord.repository_id == repository.id,
                    ContextRecord.deleted_at.is_(None),
                    text(
                        "context_records.search_vector @@ plainto_tsquery('english', :q)"
                    ).bindparams(q=task),
                )
            )
        ).all()
        fts_scores = {rid: float(score) for rid, score in rows}
    else:
        terms = _tokenize_query(task)
        for rec in all_candidates:
            haystack = f"{rec.title} {rec.content} {rec.source_reference}".lower()
            hits = sum(1 for t in terms if t in haystack)
            if hits > 0:
                fts_scores[rec.id] = float(hits) / max(1, len(terms))

    # Rank: exact link > verified > FTS relevance > recency.
    scored: list[tuple[float, ContextRecord]] = []
    for rec in all_candidates:
        score = 0.0
        if rec.id in exact_record_ids:
            score += 10.0
        if rec.id in fts_scores:
            score += fts_scores[rec.id] * 5.0
        if rec.verification_status == VerificationStatus.VERIFIED:
            score += 1.0
        if score > 0.0 or not task.strip():
            scored.append((score, rec))

    scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
    selected = [rec for _, rec in scored[:max_items]]

    freshness_map = await evaluate_context_freshness_batch(
        db,
        repository=repository,
        records=selected,
        branch_name=branch_name,
        target_commit=target_commit,
        actor=actor,
    )
    relevant_keys: set[str] = set(target_stable_keys)
    for e in matched_entities:
        relevant_keys.add(f"file:{e.file_path}")
    if selected:
        for ent_key, ent_path in (
            await db.execute(
                select(CodeEntity.stable_key, CodeEntity.file_path)
                .join(ContextEntityLink, ContextEntityLink.entity_id == CodeEntity.id)
                .where(
                    ContextEntityLink.organization_id == repository.organization_id,
                    ContextEntityLink.context_record_id.in_([r.id for r in selected]),
                )
            )
        ).all():
            relevant_keys.add(ent_key)
            relevant_keys.add(f"file:{ent_path}")
    impact_warnings = (
        await list_impact_warnings(
            db,
            actor=actor,
            repository=repository,
            branch_name=branch_name,
            commit_sha=target_commit,
            unacknowledged_only=True,
            related_stable_keys=relevant_keys,
        )
        if relevant_keys
        else []
    )

    items: list[dict[str, Any]] = []
    total_tokens = 0
    for rec in selected:
        freshness = freshness_map.get(rec.id, FreshnessStatus.UNKNOWN)
        item_text = f"{rec.title}\n{rec.content}"
        total_tokens += estimate_tokens(item_text)
        items.append(
            {
                "id": str(rec.id),
                "context_type": rec.context_type.value,
                "title": rec.title,
                "content": rec.content,
                "verification_status": rec.verification_status.value,
                "freshness_status": freshness.value,
                "match_reason": "exact_entity" if rec.id in exact_record_ids else "fts",
                "source": {
                    "type": rec.source_type.value,
                    "reference": rec.source_reference,
                    "valid_from_commit": rec.valid_from_commit,
                    "invalidated_by_commit": rec.invalidated_by_commit,
                },
            }
        )

    # Also include direct matched symbols summary so agents get deterministic code signatures.
    symbols_out = [
        {
            "stable_key": e.stable_key,
            "entity_type": e.entity_type.value,
            "file_path": e.file_path,
            "symbol_name": e.symbol_name,
            "signature": e.signature,
            "start_line": e.start_line,
            "end_line": e.end_line,
        }
        for e in matched_entities[:25]
    ]
    total_tokens += estimate_tokens(json.dumps(symbols_out))
    latency_ms = int((time.perf_counter() - started) * 1000)

    warnings: list[str] = []
    if any(i["freshness_status"] == FreshnessStatus.INVALIDATED.value for i in items):
        warnings.append("One or more returned items are marked invalidated.")
    if any(i["freshness_status"] == FreshnessStatus.NEEDS_REVALIDATION.value for i in items):
        warnings.append("One or more returned items need revalidation after recent code changes.")
    if impact_warnings:
        warnings.append(
            f"{len(impact_warnings)} unacknowledged impact warning(s) affect linked code entities."
        )
    if any(i["verification_status"] == VerificationStatus.CONFLICTED.value for i in items):
        warnings.append("One or more returned items are conflicted; human review required.")

    db.add(
        RetrievalEvent(
            organization_id=repository.organization_id,
            repository_id=repository.id,
            branch_name=branch_name or repository.default_branch,
            commit_sha=target_commit,
            agent_id=actor.agent_id,
            request_id=request_id_var.get(),
            package_version="v1",
            candidate_count=candidate_count,
            selected_record_ids=[str(r.id) for r in selected],
            estimated_tokens=total_tokens,
            actual_tokens=None,
            cache_hit=False,
            latency_ms=latency_ms,
            created_at=_utcnow(),
        )
    )
    await db.commit()

    return {
        "repository_snapshot": {
            "repository_id": str(repository.id),
            "branch": branch_name or repository.default_branch,
            "commit_sha": target_commit,
            "index_watermark": branch.last_indexed_commit_sha
            if branch
            else repository.last_indexed_commit,
        },
        "items": items,
        "matched_symbols": symbols_out,
        "warnings": warnings,
        "impact_warnings": impact_warnings,
        "untrusted_data": True,
        "trust_notice": UNTRUSTED_DATA_NOTICE,
        "token_metadata": {
            "estimated_tokens": total_tokens,
            "estimation_method": ESTIMATION_METHOD,
            "actual_tokens": None,
            "baseline_tokens": None,
            "savings": None,
        },
    }
