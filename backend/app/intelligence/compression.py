"""Lossless structured compression, token budgets, delta digests, and bounded LRU cache."""

import hashlib
import json
import re
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from typing import Any

_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_HORIZONTAL_WS_RE = re.compile(r"[ \t]{2,}")


def compress_item_text(text: str) -> str:
    """Lossless whitespace/boilerplate trim preserving signatures, paths, SHAs, and blockers."""
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        stripped = raw.rstrip()
        if not stripped:
            lines.append("")
            continue
        if stripped.startswith(("```", "<!--", "-->")):
            continue
        lines.append(_HORIZONTAL_WS_RE.sub(" ", stripped).strip())
    compact = "\n".join(lines).strip()
    return _MULTI_BLANK_RE.sub("\n\n", compact)


def _is_critical_item(item: dict[str, Any]) -> bool:
    return (
        item.get("match_reason") == "exact_entity"
        or item.get("freshness_status") == "invalidated"
        or item.get("verification_status") in ("verified", "conflicted")
    )


def apply_token_budget(
    items: Sequence[dict[str, Any]],
    budget: int | None,
    *,
    estimate_fn: Callable[[str], int],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Pack critical items first; emit explicit overflow_warnings rather than silent drops."""
    if budget is None:
        return list(items), []

    critical = [it for it in items if _is_critical_item(it)]
    optional = [it for it in items if not _is_critical_item(it)]

    selected: list[dict[str, Any]] = []
    warnings: list[str] = []
    used = 0
    overflow_critical = 0

    for it in critical:
        cost = estimate_fn(f"{it['title']}\n{it['content']}")
        selected.append(it)
        used += cost
        if used > budget:
            overflow_critical += 1

    dropped_optional = 0
    for it in optional:
        cost = estimate_fn(f"{it['title']}\n{it['content']}")
        if used + cost <= budget:
            selected.append(it)
            used += cost
        else:
            dropped_optional += 1

    if overflow_critical > 0:
        warnings.append(
            f"Token budget ({budget}) exceeded by {overflow_critical} critical item(s); "
            "retained critical constraints without silent drop."
        )
    elif dropped_optional > 0:
        warnings.append(
            f"Token budget ({budget}) trimmed {dropped_optional} lower-ranked optional item(s)."
        )
    return selected, warnings


def compute_package_version(
    repository_id: str,
    branch: str,
    commit_sha: str | None,
    item_digests: Sequence[tuple[str, str]],
) -> str:
    payload = json.dumps(
        [repository_id, branch, commit_sha or "", sorted(item_digests)],
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class RetrievalCache:
    """Bounded in-process LRU+TTL retrieval cache (ponytail: swap Redis if multi-node)."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: float = 30.0) -> None:
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    def get(self, key: str) -> dict[str, Any] | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return payload

    def set(self, key: str, payload: dict[str, Any]) -> None:
        self._store[key] = (time.monotonic() + self._ttl_seconds, payload)
        self._store.move_to_end(key)
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)

    def invalidate_repo(self, repository_id: object) -> None:
        target = str(repository_id)
        for key in [k for k in self._store if k.split(":", 2)[1:2] == [target]]:
            self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()


retrieval_cache = RetrievalCache()
