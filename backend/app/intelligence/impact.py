"""Cross-commit entity diff classifier and NetworkX 0-1 hop reverse-dependency traversal."""

from dataclasses import dataclass
from typing import Literal

import networkx as nx

from app.models.enums import EdgeType, EntityType

EntityChangeKind = Literal["deleted", "signature_changed", "body_changed", "added"]


@dataclass(frozen=True)
class EntitySnapshot:
    stable_key: str
    entity_type: EntityType
    file_path: str
    signature: str | None
    content_sha256: str | None
    enclosing_class: str | None = None


@dataclass(frozen=True)
class EntityDiff:
    stable_key: str
    change_kind: EntityChangeKind
    origin_file_key: str
    enclosing_class_key: str | None = None


@dataclass(frozen=True)
class ImpactHit:
    affected_stable_key: str
    severity: str
    hop_distance: int
    evidence_path: list[str]


def _class_key(snap: EntitySnapshot) -> str | None:
    if snap.enclosing_class:
        return f"class:{snap.file_path}:{snap.enclosing_class}"
    return None


def classify_entity_diffs(
    baseline: dict[str, EntitySnapshot],
    target: dict[str, EntitySnapshot],
) -> list[EntityDiff]:
    """Compare baseline and target commit entity snapshots into diff seeds."""
    diffs: list[EntityDiff] = []
    files_with_symbol_diffs: set[str] = set()
    file_keys_present_both: list[str] = []

    for key in sorted(set(baseline) | set(target)):
        b = baseline.get(key)
        t = target.get(key)
        if b is not None and t is None:
            diffs.append(
                EntityDiff(
                    stable_key=key,
                    change_kind="deleted",
                    origin_file_key=f"file:{b.file_path}",
                    enclosing_class_key=_class_key(b),
                )
            )
            if b.entity_type != EntityType.FILE:
                files_with_symbol_diffs.add(f"file:{b.file_path}")
        elif b is None and t is not None:
            diffs.append(
                EntityDiff(
                    stable_key=key,
                    change_kind="added",
                    origin_file_key=f"file:{t.file_path}",
                    enclosing_class_key=_class_key(t),
                )
            )
            if t.entity_type != EntityType.FILE:
                files_with_symbol_diffs.add(f"file:{t.file_path}")
        elif b is not None and t is not None:
            if b.entity_type == EntityType.FILE:
                file_keys_present_both.append(key)
                continue
            if b.signature != t.signature:
                diffs.append(
                    EntityDiff(
                        stable_key=key,
                        change_kind="signature_changed",
                        origin_file_key=f"file:{t.file_path}",
                        enclosing_class_key=_class_key(t),
                    )
                )
                files_with_symbol_diffs.add(f"file:{t.file_path}")
            elif b.content_sha256 != t.content_sha256:
                diffs.append(
                    EntityDiff(
                        stable_key=key,
                        change_kind="body_changed",
                        origin_file_key=f"file:{t.file_path}",
                        enclosing_class_key=_class_key(t),
                    )
                )
                files_with_symbol_diffs.add(f"file:{t.file_path}")

    # Seed file-level body_changed only when a changed file has zero symbol-level diffs.
    for fkey in file_keys_present_both:
        if fkey in files_with_symbol_diffs:
            continue
        b_f = baseline[fkey]
        t_f = target[fkey]
        if b_f.content_sha256 != t_f.content_sha256:
            diffs.append(
                EntityDiff(
                    stable_key=fkey,
                    change_kind="body_changed",
                    origin_file_key=fkey,
                    enclosing_class_key=None,
                )
            )

    return diffs


def compute_downstream_impacts(
    *,
    reverse_file_edges: list[tuple[str, str, EdgeType]],
    symbols_by_file: dict[str, list[str]],
    diffs: list[EntityDiff],
    max_depth: int = 3,
) -> dict[str, ImpactHit]:
    """Traverse reverse IMPORTS/REEXPORTS edges with 0-1 hop downstream symbol expansion."""
    g_files: nx.DiGraph[str] = nx.DiGraph()
    for imported_key, importer_key, edge_type in reverse_file_edges:
        if edge_type in (EdgeType.IMPORTS, EdgeType.REEXPORTS):
            g_files.add_edge(imported_key, importer_key, weight=1, edge_type=edge_type.value)

    best: dict[str, ImpactHit] = {}

    def _record(hit: ImpactHit) -> None:
        cur = best.get(hit.affected_stable_key)
        if cur is None:
            best[hit.affected_stable_key] = hit
            return
        cur_rank = (
            1 if cur.severity == "high" else 0,
            -cur.hop_distance,
            -len(cur.evidence_path),
            tuple(cur.evidence_path),
        )
        new_rank = (
            1 if hit.severity == "high" else 0,
            -hit.hop_distance,
            -len(hit.evidence_path),
            tuple(hit.evidence_path),
        )
        if new_rank > cur_rank:
            best[hit.affected_stable_key] = hit

    for diff in diffs:
        if diff.change_kind == "added":
            continue
        if diff.change_kind in ("deleted", "signature_changed"):
            severity = "high"
            cutoff = max_depth
        else:
            severity = "warning"
            cutoff = 1

        # Hop 0: never bounce back to untouched sibling symbols in the origin file.
        _record(ImpactHit(diff.stable_key, severity, 0, [diff.stable_key]))
        if diff.enclosing_class_key and diff.enclosing_class_key != diff.stable_key:
            _record(
                ImpactHit(
                    diff.enclosing_class_key,
                    severity,
                    0,
                    [diff.stable_key, diff.enclosing_class_key],
                )
            )
        if diff.origin_file_key != diff.stable_key:
            _record(
                ImpactHit(
                    diff.origin_file_key,
                    severity,
                    0,
                    [diff.stable_key, diff.origin_file_key],
                )
            )
        elif diff.change_kind == "deleted":
            for sym_key in symbols_by_file.get(diff.origin_file_key, ()):
                if sym_key != diff.stable_key:
                    _record(ImpactHit(sym_key, severity, 0, [diff.stable_key, sym_key]))

        if diff.origin_file_key not in g_files:
            continue

        dists, paths = nx.single_source_dijkstra(
            g_files, source=diff.origin_file_key, cutoff=cutoff, weight="weight"
        )
        for importer_key, raw_dist in dists.items():
            dist = int(raw_dist)
            if dist < 1 or dist > cutoff:
                continue
            path_nodes = list(paths[importer_key])
            prefix = (
                path_nodes
                if diff.stable_key == diff.origin_file_key
                else [diff.stable_key, *path_nodes]
            )
            _record(ImpactHit(importer_key, severity, dist, prefix))
            for sym_key in symbols_by_file.get(importer_key, ()):
                _record(ImpactHit(sym_key, severity, dist, [*prefix, sym_key]))

    return best
