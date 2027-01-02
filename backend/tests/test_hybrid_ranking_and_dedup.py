"""Wave 1 tests: configurable embeddings, hybrid cosine+FTS ranking, state-safe dedup."""

import pytest
from app.core.config import Settings, get_settings
from app.core.permissions import ActorContext
from app.domain.context.service import create_context_record, retrieve_context_package
from app.intelligence.embeddings import cosine_similarity, embed_texts
from app.intelligence.retrieval import deduplicate_candidates, score_candidate
from app.models.context import ContextEmbedding, ContextRecord
from app.models.enums import (
    ContextType,
    FreshnessStatus,
    MemberRole,
    SourceType,
    VerificationStatus,
)
from app.models.identity import Repository
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


async def test_local_hash_embeddings_and_cosine_similarity() -> None:
    settings = get_settings()
    v1, v2, v3 = await embed_texts(
        [
            "JWT authentication session token validation",
            "session token validation for JWT auth",
            "CSS flexbox grid margin padding layout",
        ],
        settings,
    )
    assert len(v1) == settings.embedding_dim
    assert cosine_similarity(v1, v2) > cosine_similarity(v1, v3)


async def test_openai_compat_without_api_key_raises() -> None:
    bad_settings = Settings(
        embedding_provider="openai_compat",
        embedding_api_key="",
    )
    with pytest.raises(ValueError, match="EMBEDDING_API_KEY is required"):
        await embed_texts(["auth session token"], bad_settings)


def test_weighted_ranking_and_state_preserving_dedup() -> None:
    base_kwargs = {
        "organization_id": None,
        "repository_id": None,
        "branch_id": None,
        "context_type": ContextType.IMPLEMENTATION_FACT,
        "title": "Auth rule",
        "content": "Require signed bearer token.",
        "structured_payload": {},
        "source_type": SourceType.DEVELOPER,
        "source_reference": "doc-1",
    }
    r_verified = ContextRecord(verification_status=VerificationStatus.VERIFIED, **base_kwargs)
    r_verified_dup = ContextRecord(verification_status=VerificationStatus.VERIFIED, **base_kwargs)
    r_conflicted = ContextRecord(verification_status=VerificationStatus.CONFLICTED, **base_kwargs)

    s_ver = score_candidate(
        r_verified,
        is_exact=False,
        fts_score=0.5,
        vector_score=0.6,
        freshness=FreshnessStatus.CURRENT,
    )
    s_conf = score_candidate(
        r_conflicted,
        is_exact=False,
        fts_score=0.5,
        vector_score=0.6,
        freshness=FreshnessStatus.CURRENT,
    )
    assert s_ver > s_conf

    deduped = deduplicate_candidates(
        [(s_ver, r_verified), (s_ver - 0.1, r_verified_dup), (s_conf, r_conflicted)]
    )
    # Duplicate verified record collapsed; conflicted record preserved.
    assert len(deduped) == 2
    assert {r.verification_status for _, r in deduped} == {
        VerificationStatus.VERIFIED,
        VerificationStatus.CONFLICTED,
    }


async def test_embedding_persisted_and_hybrid_retrieval(db_session: AsyncSession) -> None:
    user, org, _ = await create_user_with_org(db_session, username="emb-u1", org_slug="emb-org")
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="901",
        owner="emb-org",
        name="hybrid",
        full_name="emb-org/hybrid",
        default_branch="main",
    )
    db_session.add(repo)
    await db_session.commit()

    actor = ActorContext(kind="user", user_id=user.id, org_roles={org.id: MemberRole.OWNER})
    rec, _ = await create_context_record(
        db_session,
        actor=actor,
        repository=repo,
        branch_name="main",
        context_type=ContextType.ARCHITECTURE_DECISION,
        title="Token rotation policy",
        content="Rotate refresh tokens on every exchange.",
        structured_payload={},
        source_type=SourceType.DEVELOPER,
        source_reference="rfc-10",
        requested_status=VerificationStatus.VERIFIED,
    )

    embs = (
        (
            await db_session.execute(
                select(ContextEmbedding).where(ContextEmbedding.context_record_id == rec.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(embs) == 1
    assert embs[0].dimensions == get_settings().embedding_dim

    pkg = await retrieve_context_package(
        db_session,
        actor=actor,
        repository=repo,
        branch_name="main",
        commit_sha=None,
        task="rotate refresh token exchange",
        files=[],
        symbols=[],
        use_cache=False,
    )
    assert len(pkg["items"]) == 1
    assert pkg["items"][0]["id"] == str(rec.id)
