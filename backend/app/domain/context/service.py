"""Shared context domain service: secret scanning, verification rules, history, and retrieval."""

import hashlib
import json
import re
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import request_id_var
from app.core.permissions import ActorContext, require_org_member, require_repo_access
from app.domain.impact.service import (
    UNTRUSTED_DATA_NOTICE,
    evaluate_context_freshness_batch,
    list_impact_warnings,
)
from app.intelligence.compression import (
    apply_token_budget,
    compress_item_text,
    compute_package_version,
    retrieval_cache,
)
from app.intelligence.embeddings import cosine_similarity, embed_texts
from app.intelligence.retrieval import deduplicate_candidates, score_candidate
from app.intelligence.snapshot import scan_for_secrets
from app.intelligence.token_estimator import ESTIMATION_METHOD, estimate_tokens
from app.models.context import ContextEmbedding, ContextEntityLink, ContextRecord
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

    settings = get_settings()
    if settings.embedding_provider != "none":
        vectors = await embed_texts([f"{title}\n{content}"], settings)
        if vectors:
            db.add(
                ContextEmbedding(
                    organization_id=repository.organization_id,
                    repository_id=repository.id,
                    context_record_id=record.id,
                    model=settings.embedding_model,
                    dimensions=len(vectors[0]),
                    vector_json=vectors[0],
                    created_at=_utcnow(),
                )
            )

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
    token_budget: int | None = None,
    previous_package_version: str | None = None,
    compress: bool = True,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Hybrid exact + FTS + vector retrieval with ranking, dedup, compression, budget & delta."""
    started = time.perf_counter()
    require_repo_access(
        actor, repository.organization_id, repository.id, required_scope="context:read"
    )
    settings = get_settings()
    effective_branch = branch_name or repository.default_branch
    branch = await resolve_branch(db, repository.id, effective_branch)
    target_commit = commit_sha or (
        branch.last_indexed_commit_sha if branch else repository.last_indexed_commit
    )

    q_fp = hashlib.sha256(
        json.dumps(
            [
                task,
                sorted(files),
                sorted(symbols),
                max_items,
                token_budget,
                compress,
                str(actor.agent_id or actor.user_id or ""),
            ],
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()[:16]
    cache_key = (
        f"{repository.organization_id}:{repository.id}:{effective_branch}:"
        f"{target_commit or ''}:{q_fp}"
    )
    if use_cache and previous_package_version is None:
        cached = retrieval_cache.get(cache_key)
        if cached is not None:
            latency_ms = int((time.perf_counter() - started) * 1000)
            out_cached = {
                **cached,
                "token_metadata": {
                    **cached["token_metadata"],
                    "cache_hit": True,
                    "latency_ms": latency_ms,
                },
            }
            db.add(
                RetrievalEvent(
                    organization_id=repository.organization_id,
                    repository_id=repository.id,
                    branch_name=effective_branch,
                    commit_sha=target_commit,
                    agent_id=actor.agent_id,
                    request_id=request_id_var.get(),
                    package_version=out_cached["package_version"],
                    candidate_count=0,
                    selected_record_ids=[i["id"] for i in out_cached["items"]],
                    estimated_tokens=out_cached["token_metadata"]["estimated_tokens"],
                    actual_tokens=None,
                    cache_hit=True,
                    latency_ms=latency_ms,
                    created_at=_utcnow(),
                )
            )
            await db.commit()
            return out_cached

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

    # 3. Vector similarity scores (tenant-scoped embeddings).
    vec_scores: dict[UUID, float] = {}
    if settings.embedding_provider != "none" and task.strip() and all_candidates:
        q_vecs = await embed_texts([task], settings)
        if q_vecs:
            q_vec = q_vecs[0]
            emb_rows = (
                (
                    await db.execute(
                        select(ContextEmbedding).where(
                            ContextEmbedding.organization_id == repository.organization_id,
                            ContextEmbedding.repository_id == repository.id,
                            ContextEmbedding.model == settings.embedding_model,
                            ContextEmbedding.context_record_id.in_([r.id for r in all_candidates]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for emb in emb_rows:
                sim = cosine_similarity(q_vec, emb.vector_json)
                if sim > 0.0:
                    vec_scores[emb.context_record_id] = sim

    # Batch freshness up front for weighted ranking (hard gates already applied above).
    all_freshness = await evaluate_context_freshness_batch(
        db,
        repository=repository,
        records=all_candidates,
        branch_name=branch_name,
        target_commit=target_commit,
        actor=actor,
    )

    # Rank: exact link + dep distance + FTS + vector + freshness + verification + provenance.
    scored: list[tuple[float, ContextRecord]] = []
    for rec in all_candidates:
        is_exact = rec.id in exact_record_ids
        fts_s = fts_scores.get(rec.id, 0.0)
        vec_s = vec_scores.get(rec.id, 0.0)
        if not is_exact and fts_s == 0.0 and vec_s <= 0.0 and task.strip():
            continue
        score = score_candidate(
            rec,
            is_exact=is_exact,
            fts_score=fts_s,
            vector_score=vec_s,
            freshness=all_freshness.get(rec.id, FreshnessStatus.UNKNOWN),
        )
        scored.append((score, rec))

    scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
    deduped = deduplicate_candidates(scored)
    selected = [rec for _, rec in deduped[:max_items]]
    freshness_map = all_freshness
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
    baseline_tokens = 0
    for rec in selected:
        freshness = freshness_map.get(rec.id, FreshnessStatus.UNKNOWN)
        raw_content = rec.content
        baseline_tokens += estimate_tokens(f"{rec.title}\n{raw_content}")
        final_content = compress_item_text(raw_content) if compress else raw_content
        items.append(
            {
                "id": str(rec.id),
                "context_type": rec.context_type.value,
                "title": rec.title,
                "content": final_content,
                "verification_status": rec.verification_status.value,
                "freshness_status": freshness.value,
                "match_reason": "exact_entity" if rec.id in exact_record_ids else "hybrid",
                "source": {
                    "type": rec.source_type.value,
                    "reference": rec.source_reference,
                    "valid_from_commit": rec.valid_from_commit,
                    "invalidated_by_commit": rec.invalidated_by_commit,
                },
            }
        )

    # Account for raw un-deduplicated candidate text in baseline comparison.
    if len(all_candidates) > len(selected):
        baseline_tokens = sum(estimate_tokens(f"{r.title}\n{r.content}") for r in all_candidates)

    items, budget_warnings = apply_token_budget(items, token_budget, estimate_fn=estimate_tokens)
    total_tokens = sum(estimate_tokens(f"{i['title']}\n{i['content']}") for i in items)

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
    sym_tokens = estimate_tokens(json.dumps(symbols_out))
    total_tokens += sym_tokens
    baseline_tokens += sym_tokens
    savings = max(0, baseline_tokens - total_tokens)
    latency_ms = int((time.perf_counter() - started) * 1000)

    item_digests = [
        (
            i["id"],
            hashlib.sha256(
                f"{i['title']}\n{i['content']}\n{i['freshness_status']}".encode()
            ).hexdigest()[:12],
        )
        for i in items
    ]
    package_version = compute_package_version(
        str(repository.id), effective_branch, target_commit, item_digests
    )

    delta: dict[str, Any] | None = None
    if previous_package_version is not None:
        if previous_package_version == package_version:
            delta = {
                "previous_package_version": previous_package_version,
                "changed": False,
                "unchanged_ids": [i["id"] for i in items],
                "added_ids": [],
            }
        else:
            delta = {
                "previous_package_version": previous_package_version,
                "changed": True,
                "unchanged_ids": [],
                "added_ids": [i["id"] for i in items],
            }

    warnings: list[str] = list(budget_warnings)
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

    response_payload: dict[str, Any] = {
        "repository_snapshot": {
            "repository_id": str(repository.id),
            "branch": effective_branch,
            "commit_sha": target_commit,
            "index_watermark": branch.last_indexed_commit_sha
            if branch
            else repository.last_indexed_commit,
        },
        "package_version": package_version,
        "delta": delta,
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
            "baseline_tokens": baseline_tokens,
            "savings": savings,
            "cache_hit": False,
            "latency_ms": latency_ms,
        },
    }

    if use_cache:
        retrieval_cache.set(cache_key, response_payload)

    db.add(
        RetrievalEvent(
            organization_id=repository.organization_id,
            repository_id=repository.id,
            branch_name=effective_branch,
            commit_sha=target_commit,
            agent_id=actor.agent_id,
            request_id=request_id_var.get(),
            package_version=package_version,
            candidate_count=candidate_count,
            selected_record_ids=[i["id"] for i in items],
            estimated_tokens=total_tokens,
            actual_tokens=None,
            cache_hit=False,
            latency_ms=latency_ms,
            created_at=_utcnow(),
        )
    )
    await db.commit()
    return response_payload
