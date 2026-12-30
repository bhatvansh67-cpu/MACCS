"""Transactional repository indexing service with incremental SHA-256 AST reuse and impact."""

from collections import Counter
from datetime import UTC, datetime
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.events import publish_repo_event
from app.intelligence.compression import retrieval_cache
from app.intelligence.impact import (
    EntitySnapshot,
    classify_entity_diffs,
    compute_downstream_impacts,
)
from app.intelligence.parsers.ts_js import (
    TS_JS_EXTENSIONS,
    ParsedEdge,
    ParsedEntity,
    _sha256_bytes,
    parse_ts_js_file,
    resolve_import,
)
from app.intelligence.snapshot import SnapshotBundle
from app.intelligence.tsconfig import TsConfigAliases, parse_tsconfig
from app.models.context import ContextEntityLink, ContextRecord
from app.models.enums import EdgeType, EntityType
from app.models.graph import Branch, ChangeSet, CodeEntity, Commit, DependencyEdge, ImpactResult
from app.models.identity import Repository


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def _resolve_baseline_sha(
    db: AsyncSession,
    *,
    repository_id: UUID,
    commit_sha: str,
    candidates: list[str | None],
) -> str | None:
    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand == commit_sha or cand in seen:
            continue
        seen.add(cand)
        exists = (
            await db.execute(
                select(CodeEntity.id)
                .where(
                    CodeEntity.repository_id == repository_id,
                    CodeEntity.commit_sha == cand,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if exists is not None:
            return cand
    return None


def _entity_snapshot(ent: CodeEntity) -> EntitySnapshot:
    meta = ent.metadata_json or {}
    return EntitySnapshot(
        stable_key=ent.stable_key,
        entity_type=ent.entity_type,
        file_path=ent.file_path,
        signature=ent.signature,
        content_sha256=meta.get("content_sha256"),
        enclosing_class=meta.get("class"),
    )


async def index_repository_snapshot(
    db: AsyncSession,
    *,
    organization_id: UUID,
    repository_id: UUID,
    branch_name: str,
    commit_sha: str,
    bundle: SnapshotBundle,
    parent_shas: list[str] | None = None,
    baseline_sha: str | None = None,
    commit_message: str | None = None,
) -> dict[str, object]:
    """Incrementally parse a snapshot, persist ChangeSet + ImpactResult, and isolate branches."""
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
        branch.latest_commit_sha = commit_sha
        branch.sync_status = "indexing"

    candidate_baselines: list[str | None] = [
        baseline_sha,
        *(parent_shas or []),
        branch.last_indexed_commit_sha,
        repo.last_indexed_commit,
    ]
    effective_baseline_sha = await _resolve_baseline_sha(
        db,
        repository_id=repository_id,
        commit_sha=commit_sha,
        candidates=candidate_baselines,
    )

    baseline_rows: list[CodeEntity] = []
    baseline_by_key: dict[str, CodeEntity] = {}
    baseline_by_file: dict[str, list[CodeEntity]] = {}
    if effective_baseline_sha is not None:
        baseline_rows = list(
            (
                await db.execute(
                    select(CodeEntity).where(
                        CodeEntity.repository_id == repository_id,
                        CodeEntity.commit_sha == effective_baseline_sha,
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in baseline_rows:
            baseline_by_key[row.stable_key] = row
            baseline_by_file.setdefault(row.file_path, []).append(row)

    tsconfig_file = bundle.files.get("tsconfig.json")
    tsconfig = (
        parse_tsconfig(tsconfig_file.content.decode("utf-8", errors="ignore"))
        if tsconfig_file is not None
        else TsConfigAliases()
    )
    known_files = set(bundle.files.keys())

    parsed_entities: list[ParsedEntity] = []
    parsed_edges: list[ParsedEdge] = []
    raw_imports: list[tuple[str, str, EdgeType]] = []
    languages_detected: Counter[str] = Counter()
    files_reused = 0
    files_reparsed = 0
    files_unsupported = 0
    changed_file_paths_set: set[str] = set()
    target_ts_js_files: set[str] = set()

    for rel_path, snap in sorted(bundle.files.items()):
        ext = PurePosixPath(rel_path).suffix.lower()
        lang_info = TS_JS_EXTENSIONS.get(ext)
        if lang_info is None:
            files_unsupported += 1
            continue
        language_name, grammar_key = lang_info
        languages_detected[language_name] += 1
        target_ts_js_files.add(rel_path)

        file_sha = _sha256_bytes(snap.content)
        b_file = baseline_by_key.get(f"file:{rel_path}")
        b_meta = b_file.metadata_json if b_file is not None else {}

        if (
            effective_baseline_sha is not None
            and b_file is not None
            and b_meta.get("content_sha256") == file_sha
            and isinstance(b_meta.get("raw_imports"), list)
        ):
            files_reused += 1
            file_key = f"file:{rel_path}"
            for b_ent in baseline_by_file.get(rel_path, []):
                parsed_entities.append(
                    ParsedEntity(
                        stable_key=b_ent.stable_key,
                        entity_type=b_ent.entity_type,
                        language=b_ent.language,
                        file_path=b_ent.file_path,
                        symbol_name=b_ent.symbol_name,
                        start_line=b_ent.start_line or 1,
                        end_line=b_ent.end_line or 1,
                        signature=b_ent.signature,
                        metadata_json=dict(b_ent.metadata_json or {}),
                    )
                )
                if b_ent.entity_type == EntityType.METHOD:
                    cls_name = (b_ent.metadata_json or {}).get("class")
                    if cls_name:
                        parsed_edges.append(
                            ParsedEdge(
                                source_key=f"class:{rel_path}:{cls_name}",
                                target_key=b_ent.stable_key,
                                edge_type=EdgeType.DEFINES,
                            )
                        )
                elif b_ent.entity_type != EntityType.FILE:
                    parsed_edges.append(
                        ParsedEdge(
                            source_key=file_key,
                            target_key=b_ent.stable_key,
                            edge_type=EdgeType.DEFINES,
                        )
                    )
            for imp in b_meta["raw_imports"]:
                raw_imports.append((rel_path, imp["specifier"], EdgeType(imp["edge_type"])))
        else:
            files_reparsed += 1
            if effective_baseline_sha is not None:
                changed_file_paths_set.add(rel_path)
            file_ents, file_edges, file_imports = parse_ts_js_file(
                rel_path, snap.content, language_name=language_name, grammar_key=grammar_key
            )
            parsed_entities.extend(file_ents)
            parsed_edges.extend(file_edges)
            for imp in file_imports:
                raw_imports.append((rel_path, imp["specifier"], EdgeType(imp["edge_type"])))

    if effective_baseline_sha is not None:
        deleted_files = set(baseline_by_file.keys()) - target_ts_js_files
        changed_file_paths_set.update(deleted_files)
    else:
        deleted_files = set()
        changed_file_paths_set.update(target_ts_js_files)

    # Deduplicate entities by stable_key while keeping deterministic ordering.
    unique_entities: dict[str, ParsedEntity] = {}
    for ent in parsed_entities:
        unique_entities.setdefault(ent.stable_key, ent)
    final_entities = list(unique_entities.values())

    unresolved_internal: list[dict[str, str]] = []
    external_packages: Counter[str] = Counter()
    seen_edges: set[tuple[str, str, EdgeType]] = {
        (e.source_key, e.target_key, e.edge_type) for e in parsed_edges
    }

    for src_file, specifier, edge_type in raw_imports:
        resolved, is_external = resolve_import(src_file, specifier, known_files, tsconfig)
        if resolved is not None:
            edge_key = (f"file:{src_file}", f"file:{resolved}", edge_type)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                parsed_edges.append(
                    ParsedEdge(source_key=edge_key[0], target_key=edge_key[1], edge_type=edge_type)
                )
        elif is_external:
            external_packages[specifier] += 1
        else:
            unresolved_internal.append({"source": src_file, "specifier": specifier})

    changed_file_paths = sorted(changed_file_paths_set)
    effective_parents = (
        list(parent_shas)
        if parent_shas
        else ([effective_baseline_sha] if effective_baseline_sha else [])
    )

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
            parent_shas=effective_parents,
            message=commit_message,
            committed_at=_utcnow(),
            changed_files=changed_file_paths,
            processing_status="indexing",
        )
        db.add(commit)
        await db.flush()
    else:
        commit.parent_shas = effective_parents
        commit.changed_files = changed_file_paths
        commit.processing_status = "indexing"

    # Upsert entities in place by stable_key so existing entity UUIDs stay stable.
    existing_entities = list(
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

    for ent in final_entities:
        seen_keys.add(ent.stable_key)
        existing_row = entity_by_key.get(ent.stable_key)
        if existing_row is None:
            new_row = CodeEntity(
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
            db.add(new_row)
            entity_by_key[ent.stable_key] = new_row
        else:
            existing_row.entity_type = ent.entity_type
            existing_row.language = ent.language
            existing_row.file_path = ent.file_path
            existing_row.symbol_name = ent.symbol_name
            existing_row.start_line = ent.start_line
            existing_row.end_line = ent.end_line
            existing_row.signature = ent.signature
            existing_row.metadata_json = ent.metadata_json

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
        entity_by_key.pop(key, None)

    for edge in parsed_edges:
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

    # Compute cross-commit entity diffs, ChangeSet, and downstream NetworkX impacts.
    impacts_recorded = 0
    changed_entity_ids: list[str] = []
    if effective_baseline_sha is not None:
        baseline_snaps = {k: _entity_snapshot(v) for k, v in baseline_by_key.items()}
        target_snaps = {k: _entity_snapshot(v) for k, v in entity_by_key.items()}
        diffs = classify_entity_diffs(baseline_snaps, target_snaps)

        changed_id_set: set[str] = set()
        for d in diffs:
            target_ent = entity_by_key.get(d.stable_key)
            if target_ent is not None:
                changed_id_set.add(str(target_ent.id))
            else:
                base_ent = baseline_by_key.get(d.stable_key)
                if base_ent is not None:
                    changed_id_set.add(str(base_ent.id))
        changed_entity_ids = sorted(changed_id_set)

        # Combine target import/re-export edges with baseline incoming edges for deleted files.
        reverse_file_edges: list[tuple[str, str, EdgeType]] = [
            (e.target_key, e.source_key, e.edge_type)
            for e in parsed_edges
            if e.edge_type in (EdgeType.IMPORTS, EdgeType.REEXPORTS)
        ]
        if deleted_files:
            deleted_file_ids = [
                baseline_by_key[f"file:{fp}"].id
                for fp in deleted_files
                if f"file:{fp}" in baseline_by_key
            ]
            if deleted_file_ids:
                base_id_to_key = {v.id: k for k, v in baseline_by_key.items()}
                b_edges = (
                    (
                        await db.execute(
                            select(DependencyEdge).where(
                                DependencyEdge.repository_id == repository_id,
                                DependencyEdge.commit_sha == effective_baseline_sha,
                                DependencyEdge.edge_type.in_(
                                    (EdgeType.IMPORTS, EdgeType.REEXPORTS)
                                ),
                                DependencyEdge.target_entity_id.in_(deleted_file_ids),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for be in b_edges:
                    t_key = base_id_to_key.get(be.target_entity_id)
                    s_key = base_id_to_key.get(be.source_entity_id)
                    if t_key and s_key:
                        reverse_file_edges.append((t_key, s_key, be.edge_type))

        symbols_by_file: dict[str, list[str]] = {}
        for ent_row in (*entity_by_key.values(), *baseline_by_key.values()):
            if ent_row.entity_type != EntityType.FILE:
                fkey = f"file:{ent_row.file_path}"
                bucket = symbols_by_file.setdefault(fkey, [])
                if ent_row.stable_key not in bucket:
                    bucket.append(ent_row.stable_key)

        hits = compute_downstream_impacts(
            reverse_file_edges=reverse_file_edges,
            symbols_by_file=symbols_by_file,
            diffs=diffs,
            max_depth=get_settings().impact_max_depth,
        )
    else:
        diffs = []
        hits = {}

    # Upsert ChangeSet in place for (repository_id, commit_sha).
    change_set = (
        await db.execute(
            select(ChangeSet).where(
                ChangeSet.repository_id == repository_id,
                ChangeSet.commit_sha == commit_sha,
            )
        )
    ).scalar_one_or_none()
    if change_set is None:
        change_set = ChangeSet(
            organization_id=organization_id,
            repository_id=repository_id,
            commit_sha=commit_sha,
            parent_sha=effective_baseline_sha,
            changed_file_paths=changed_file_paths,
            changed_entity_ids=changed_entity_ids,
        )
        db.add(change_set)
        await db.flush()
    else:
        change_set.parent_sha = effective_baseline_sha
        change_set.changed_file_paths = changed_file_paths
        change_set.changed_entity_ids = changed_entity_ids

    # Upsert ImpactResult rows in place by (change_set_id, affected_entity_id) to keep acks.
    existing_impacts = {
        ir.affected_entity_id: ir
        for ir in (
            await db.execute(
                select(ImpactResult).where(ImpactResult.change_set_id == change_set.id)
            )
        )
        .scalars()
        .all()
    }
    kept_affected_ids: set[UUID] = set()
    for stable_key, hit in hits.items():
        aff_ent = entity_by_key.get(stable_key) or baseline_by_key.get(stable_key)
        if aff_ent is None:
            continue
        kept_affected_ids.add(aff_ent.id)
        existing_ir = existing_impacts.get(aff_ent.id)
        if existing_ir is None:
            db.add(
                ImpactResult(
                    organization_id=organization_id,
                    repository_id=repository_id,
                    change_set_id=change_set.id,
                    commit_sha=commit_sha,
                    affected_entity_id=aff_ent.id,
                    evidence_path=hit.evidence_path,
                    severity=hit.severity,
                )
            )
        else:
            existing_ir.severity = hit.severity
            existing_ir.evidence_path = hit.evidence_path
        impacts_recorded += 1

    for aff_id, stale_ir in existing_impacts.items():
        if aff_id not in kept_affected_ids:
            await db.delete(stale_ir)

    # Branch-isolated invalidation: never touch ContextRecord.verification_status.
    hard_keys = {d.stable_key for d in diffs if d.change_kind in ("deleted", "signature_changed")}
    if hard_keys:
        branch_filter = (
            or_(ContextRecord.branch_id == branch.id, ContextRecord.branch_id.is_(None))
            if branch_name == repo.default_branch
            else ContextRecord.branch_id == branch.id
        )
        ctx_rows = (
            (
                await db.execute(
                    select(ContextRecord)
                    .join(
                        ContextEntityLink, ContextEntityLink.context_record_id == ContextRecord.id
                    )
                    .join(CodeEntity, CodeEntity.id == ContextEntityLink.entity_id)
                    .where(
                        ContextRecord.organization_id == organization_id,
                        ContextRecord.repository_id == repository_id,
                        ContextRecord.deleted_at.is_(None),
                        branch_filter,
                        CodeEntity.stable_key.in_(hard_keys),
                    )
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        for ctx_row in ctx_rows:
            ctx_row.invalidated_by_commit = commit_sha

    coverage: dict[str, object] = {
        "languages_detected": dict(languages_detected),
        "files_parsed": files_reused + files_reparsed,
        "files_reused": files_reused,
        "files_reparsed": files_reparsed,
        "files_unsupported": files_unsupported,
        "skipped_counts": dict(bundle.skipped_counts),
        "skipped_samples": bundle.skipped_samples[:25],
        "entities_extracted": len(final_entities),
        "edges_extracted": len(parsed_edges),
        "unresolved_internal_count": len(unresolved_internal),
        "unresolved_internal_samples": unresolved_internal[:25],
        "external_imports_count": sum(external_packages.values()),
        "external_packages": sorted(external_packages.keys())[:50],
        "branch": branch_name,
        "commit_sha": commit_sha,
        "baseline_sha": effective_baseline_sha,
        "impacts_recorded": impacts_recorded,
    }

    commit.processing_status = "indexed"
    branch.last_indexed_commit_sha = commit_sha
    branch.sync_status = "synced"
    if branch_name == repo.default_branch or repo.last_indexed_commit is None:
        repo.last_indexed_commit = commit_sha
        repo.index_coverage = coverage
    if repo.index_status != "indexed":
        repo.index_status = "indexed"

    await db.commit()
    retrieval_cache.invalidate_repo(repository_id)
    event_payload = {
        "branch": branch_name,
        "commit_sha": commit_sha,
        "impacts_recorded": impacts_recorded,
    }
    await publish_repo_event(
        db,
        organization_id=organization_id,
        repository_id=repository_id,
        event_type="repository.indexed",
        payload=event_payload,
    )
    if impacts_recorded > 0:
        await publish_repo_event(
            db,
            organization_id=organization_id,
            repository_id=repository_id,
            event_type="impact.detected",
            payload=event_payload,
        )
    return coverage
