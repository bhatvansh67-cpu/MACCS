"""Wave 2 eval suite: compression token savings, budgets, delta, cache & NFR-007 latency."""

import time

from app.core.permissions import ActorContext
from app.domain.context.service import create_context_record, retrieve_context_package
from app.intelligence.compression import apply_token_budget, compress_item_text, retrieval_cache
from app.intelligence.token_estimator import estimate_tokens
from app.models.enums import ContextType, MemberRole, SourceType, VerificationStatus
from app.models.identity import Repository
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


def test_lossless_compression_preserves_critical_signals() -> None:
    raw = (
        "```\n"
        "<!-- boilerplate header -->\n"
        "Signature:   export function verifyToken(token: string): boolean\n\n\n\n"
        "Path:   src/auth/jwt.ts   Commit:   abc123def456\n"
        "Blocker:   key rotation race risk remains uncertain\n"
        "```"
    )
    out = compress_item_text(raw)
    assert "verifyToken(token: string): boolean" in out
    assert "src/auth/jwt.ts" in out
    assert "abc123def456" in out
    assert "Blocker: key rotation race risk remains uncertain" in out
    assert "```" not in out
    assert len(out) < len(raw)


def test_token_budget_keeps_critical_and_warns_on_overflow() -> None:
    items = [
        {
            "id": "1",
            "title": "Critical",
            "content": "x" * 200,
            "match_reason": "exact_entity",
            "freshness_status": "invalidated",
            "verification_status": "verified",
        },
        {
            "id": "2",
            "title": "Optional",
            "content": "y" * 200,
            "match_reason": "hybrid",
            "freshness_status": "current",
            "verification_status": "unverified",
        },
    ]
    packed, warnings = apply_token_budget(items, 20, estimate_fn=estimate_tokens)
    assert [i["id"] for i in packed] == ["1"]
    assert any("exceeded" in w for w in warnings)


async def test_eval_token_reduction_delta_cache_and_latency(db_session: AsyncSession) -> None:
    retrieval_cache.clear()
    user, org, _ = await create_user_with_org(db_session, username="eval-u1", org_slug="eval-org")
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="902",
        owner="eval-org",
        name="bench",
        full_name="eval-org/bench",
        default_branch="main",
    )
    db_session.add(repo)
    await db_session.commit()
    actor = ActorContext(kind="user", user_id=user.id, org_roles={org.id: MemberRole.OWNER})

    # Seed 3 distinct, non-duplicate records with realistic formatting noise (PRD §11 baseline).
    records = [
        (
            "SessionUser contract",
            "<!-- auto-generated comment -->\n"
            "```\n"
            "export interface SessionUser { id: string; role: string; }\n\n\n\n"
            "Path:   src/auth/service.ts   Commit:   deadbeef1234\n"
            "Blocker:   verify multi-tenant org isolation.\n"
            "```\n",
            "rfc-99",
            "SessionUser { id: string; role: string; }",
            "deadbeef1234",
        ),
        (
            "Auth token verification",
            "<!-- generated from AST scan -->\n"
            "```\n"
            "export function verifyToken(token: string): boolean\n\n\n\n"
            "Path:   src/auth/jwt.ts   Commit:   cafe9876babe\n"
            "Blocker:   key rotation window requires overlap test.\n"
            "```\n",
            "rfc-100",
            "verifyToken(token: string): boolean",
            "cafe9876babe",
        ),
        (
            "AuthSession middleware",
            "<!-- synced from code review notes -->\n"
            "```\n"
            "export async function requireSession(req: Request): Promise<SessionUser>\n\n\n\n"
            "Path:   src/middleware/session.ts   Commit:   face11223344\n"
            "Blocker:   confirm cookie SameSite=Lax on redirect.\n"
            "```\n",
            "rfc-101",
            "requireSession(req: Request): Promise<SessionUser>",
            "face11223344",
        ),
    ]
    for title, body, ref, _sig, _sha in records:
        await create_context_record(
            db_session,
            actor=actor,
            repository=repo,
            branch_name="main",
            context_type=ContextType.ARCHITECTURE_DECISION,
            title=title,
            content=body,
            structured_payload={},
            source_type=SourceType.DEVELOPER,
            source_reference=ref,
            requested_status=VerificationStatus.VERIFIED,
        )

    t0 = time.perf_counter()
    first = await retrieve_context_package(
        db_session,
        actor=actor,
        repository=repo,
        branch_name="main",
        commit_sha=None,
        task="auth session token SessionUser",
        files=[],
        symbols=[],
        compress=True,
        use_cache=True,
    )
    uncached_ms = (time.perf_counter() - t0) * 1000
    assert uncached_ms < 2000  # NFR-007

    # All 3 distinct records returned — no fake duplicate inflation.
    assert len(first["items"]) == 3
    meta = first["token_metadata"]
    assert meta["cache_hit"] is False
    assert meta["baseline_tokens"] > 0
    reduction = meta["savings"] / meta["baseline_tokens"]
    assert reduction >= 0.15, f"expected >=15% compression-only savings, got {reduction:.2%}"

    # Quality guardrail: 100% of critical signatures and commit SHAs survive compression.
    combined = "\n".join(item["content"] for item in first["items"])
    for _title, _body, _ref, sig, sha in records:
        assert sig in combined
        assert sha in combined

    # Cache hit check (< 500 ms NFR-007).
    t1 = time.perf_counter()
    cached = await retrieve_context_package(
        db_session,
        actor=actor,
        repository=repo,
        branch_name="main",
        commit_sha=None,
        task="auth session token SessionUser",
        files=[],
        symbols=[],
        compress=True,
        use_cache=True,
    )
    cached_ms = (time.perf_counter() - t1) * 1000
    assert cached["token_metadata"]["cache_hit"] is True
    assert cached_ms < 500
    assert cached["package_version"] == first["package_version"]

    # Delta retrieval with matching previous_package_version.
    delta_res = await retrieve_context_package(
        db_session,
        actor=actor,
        repository=repo,
        branch_name="main",
        commit_sha=None,
        task="auth session token SessionUser",
        files=[],
        symbols=[],
        previous_package_version=first["package_version"],
        compress=True,
        use_cache=False,
    )
    assert delta_res["delta"] is not None
    assert delta_res["delta"]["changed"] is False
    assert sorted(delta_res["delta"]["unchanged_ids"]) == sorted(i["id"] for i in first["items"])
