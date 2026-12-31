"""Optional SCIP (scip print --json) ingestion: reference edges between existing CodeEntity rows."""

from dataclasses import dataclass
from typing import Any

SYMBOL_ROLE_DEFINITION = 1


@dataclass(frozen=True)
class EntitySpan:
    stable_key: str
    file_path: str
    is_file: bool
    start_line: int
    end_line: int


def _narrowest(spans: list[EntitySpan], file_path: str, line: int) -> EntitySpan | None:
    best: EntitySpan | None = None
    file_span: EntitySpan | None = None
    for s in spans:
        if s.file_path != file_path:
            continue
        if s.is_file:
            file_span = s
        elif s.start_line <= line <= s.end_line and (
            best is None or (s.end_line - s.start_line) < (best.end_line - best.start_line)
        ):
            best = s
    return best or file_span


def scip_to_edges(doc: dict[str, Any], spans: list[EntitySpan]) -> tuple[set[tuple[str, str]], int]:
    """Return ((source_key, target_key) reference edges, unmapped_occurrence_count)."""
    documents = doc.get("documents") or []
    defs: dict[str, EntitySpan] = {}
    refs: list[tuple[str, str, int]] = []
    for d in documents:
        path = d.get("relative_path") or ""
        for occ in d.get("occurrences") or []:
            rng = occ.get("range") or []
            symbol = occ.get("symbol") or ""
            if not rng or not symbol or symbol.startswith("local "):
                continue
            line = int(rng[0]) + 1  # SCIP lines are 0-based
            if int(occ.get("symbol_roles") or 0) & SYMBOL_ROLE_DEFINITION:
                target = _narrowest(spans, path, line)
                if target is not None:
                    defs.setdefault(symbol, target)
            else:
                refs.append((symbol, path, line))
    edges: set[tuple[str, str]] = set()
    unmapped = 0
    for symbol, path, line in refs:
        dst = defs.get(symbol)
        src = _narrowest(spans, path, line)
        if dst is None or src is None:
            unmapped += 1
        elif src.stable_key != dst.stable_key:
            edges.add((src.stable_key, dst.stable_key))
    return edges, unmapped
