"""Weighted multi-factor context ranking and branch/status-preserving deduplication."""

import hashlib
from collections.abc import Sequence

from app.models.context import ContextRecord
from app.models.enums import FreshnessStatus, SourceType, VerificationStatus

_FRESHNESS_WEIGHT: dict[FreshnessStatus, float] = {
    FreshnessStatus.CURRENT: 1.5,
    FreshnessStatus.NEEDS_REVALIDATION: 0.75,
    FreshnessStatus.UNKNOWN: 0.5,
    FreshnessStatus.INVALIDATED: 0.2,
    FreshnessStatus.HISTORICAL: -1.0,
}

_VERIFICATION_WEIGHT: dict[VerificationStatus, float] = {
    VerificationStatus.VERIFIED: 2.0,
    VerificationStatus.PROPOSED: 0.75,
    VerificationStatus.UNVERIFIED: 0.25,
    VerificationStatus.CONFLICTED: 1.25,  # keep surfaced for human review
    VerificationStatus.HISTORICAL: -1.0,
}

_PROVENANCE_WEIGHT: dict[SourceType, float] = {
    SourceType.DEVELOPER: 0.6,
    SourceType.COMMIT: 0.5,
    SourceType.TEST: 0.5,
    SourceType.FILE: 0.4,
    SourceType.ISSUE: 0.4,
    SourceType.PARSER: 0.35,
    SourceType.AGENT: 0.25,
}


def score_candidate(
    record: ContextRecord,
    *,
    is_exact: bool,
    fts_score: float,
    vector_score: float,
    freshness: FreshnessStatus,
    dependency_distance: int | None = None,
) -> float:
    """Compute weighted score after hard tenant/permission/branch gates."""
    score = 0.0
    if is_exact:
        score += 10.0
    if dependency_distance is not None and dependency_distance >= 0:
        score += max(0.0, 3.0 - float(dependency_distance))
    score += fts_score * 5.0
    score += max(0.0, vector_score) * 4.0
    score += _FRESHNESS_WEIGHT.get(freshness, 0.0)
    score += _VERIFICATION_WEIGHT.get(record.verification_status, 0.0)
    score += _PROVENANCE_WEIGHT.get(record.source_type, 0.0)
    return round(score, 6)


def _content_digest(record: ContextRecord) -> str:
    norm_title = " ".join(record.title.lower().split())
    norm_body = " ".join(record.content.lower().split())
    return hashlib.sha256(f"{norm_title}\n{norm_body}".encode()).hexdigest()


def deduplicate_candidates(
    ranked: Sequence[tuple[float, ContextRecord]],
) -> list[tuple[float, ContextRecord]]:
    """Collapse duplicate title/content records only inside the same (branch, status, type)."""
    seen: set[tuple[object, VerificationStatus, object, str]] = set()
    out: list[tuple[float, ContextRecord]] = []
    for score, rec in ranked:
        key = (rec.branch_id, rec.verification_status, rec.context_type, _content_digest(rec))
        if key in seen:
            continue
        seen.add(key)
        out.append((score, rec))
    return out
