"""Transactional repository indexing service."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.parsers.ts_js import parse_ts_js_snapshot
from app.intelligence.snapshot import SnapshotBundle
from app.models.graph import Branch, CodeEntity, Commit, DependencyEdge
from app.models.identity import Repository


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def index_repository_snapshot(
    db: AsyncSession,
    *,
    organization_id: UUID,
    repository_id: UUID,
    branch_name: str,
    commit_sha: str,
    bundle: SnapshotBundle,
    parent_shas: list[str] | None = None,
    commit_message: str | None = None,
) -> dict[str, object]:
    """Parse a snapshot and persist entities/edges idempotently inside one transaction.

    Advances branch/repo last_indexed_commit watermark only after all updates succeed.
    """
    repo = (
        await db.execute(
            select(Repository).where(
                Repository.id == repository_id,
                Repository.organization_id == organization_id,
                Repository.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if repo is None:
        raise ValueError(f"Repository {repository_id} not found for organization {organization_id}")

    parsed = parse_ts_js_snapshot(bundle)

    # Upsert branch & commit records.
    branch = (
        await db.execute(
            select(Branch).where(
                Branch.repository_id == repository_id,
                Branch.name == branch_name,
            )
        )
    ).scalar_one_or_none()
    if branch is None:
        branch = Branch(
            organization_id=organization_id,
            repository_id=repository_id,
            name=branch_name,
            latest_commit_sha=commit_sha,
            sync_status="indexing",
        )
        db.add(branch)
        await db.flush()
    else:
        branch.latest_commit_sha = branch.latest_commit_sha or commit_sha
        branch.sync_status = "indexing"

    commit = (
        await db.execute(
            select(Commit).where(
                Commit.repository_id == repository_id,
                Commit.sha == commit_sha,
            )
        )
    ).scalar_one_or_none()
    if commit is None:
        commit = Commit(
            organization_id=organization_id,
            repository_id=repository_id,
            sha=commit_sha,
            parent_shas=parent_shas or [],
            message=commit_message,
            committed_at=_utcnow(),
            processing_status="indexing",
        )
        db.add(commit)
        await db.flush()

    # Upsert entities in place by stable_key so existing entity UUIDs stay stable.
    existing_entities = (
        (
            await db.execute(
                select(CodeEntity).where(
                    CodeEntity.repository_id == repository_id,
                    CodeEntity.commit_sha == commit_sha,
                )
            )
        )
        .scalars()
        .all()
    )
    entity_by_key: dict[str, CodeEntity] = {e.stable_key: e for e in existing_entities}
    seen_keys: set[str] = set()

    for ent in parsed.entities:
        seen_keys.add(ent.stable_key)
        row = entity_by_key.get(ent.stable_key)
        if row is None:
            row = CodeEntity(
                organization_id=organization_id,
                repository_id=repository_id,
                commit_sha=commit_sha,
                stable_key=ent.stable_key,
                entity_type=ent.entity_type,
                language=ent.language,
                file_path=ent.file_path,
                symbol_name=ent.symbol_name,
                start_line=ent.start_line,
                end_line=ent.end_line,
                signature=ent.signature,
                metadata_json=ent.metadata_json,
            )
            db.add(row)
            entity_by_key[ent.stable_key] = row
        else:
            row.entity_type = ent.entity_type
            row.language = ent.language
            row.file_path = ent.file_path
            row.symbol_name = ent.symbol_name
            row.start_line = ent.start_line
            row.end_line = ent.end_line
            row.signature = ent.signature
            row.metadata_json = ent.metadata_json

    await db.flush()

    # Replace dependency edges for (repo, commit) atomically to prevent duplicates on re-index.
    await db.execute(
        delete(DependencyEdge).where(
            DependencyEdge.repository_id == repository_id,
            DependencyEdge.commit_sha == commit_sha,
        )
    )

    for key in set(entity_by_key.keys()) - seen_keys:
        await db.delete(entity_by_key[key])

    for edge in parsed.edges:
        src = entity_by_key.get(edge.source_key)
        dst = entity_by_key.get(edge.target_key)
        if src is None or dst is None:
            continue
        db.add(
            DependencyEdge(
                organization_id=organization_id,
                repository_id=repository_id,
                commit_sha=commit_sha,
                source_entity_id=src.id,
                target_entity_id=dst.id,
                edge_type=edge.edge_type,
                evidence_source=edge.evidence_source,
                confidence=edge.confidence,
            )
        )

    # Advance watermarks ONLY after all entities & edges are flushed in this transaction.
    commit.processing_status = "indexed"
    branch.last_indexed_commit_sha = commit_sha
    branch.sync_status = "synced"
    repo.last_indexed_commit = commit_sha
    repo.index_status = "indexed"
    repo.index_coverage = {**parsed.coverage, "branch": branch_name, "commit_sha": commit_sha}

    await db.commit()
    return dict(repo.index_coverage)
