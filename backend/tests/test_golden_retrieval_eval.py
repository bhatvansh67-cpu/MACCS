"""Golden 20-query retrieval benchmark (PRD §10.1 / §10.3 & TRD §18.4)."""

import json
from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.permissions import ActorContext
from app.domain.context.service import create_context_record, retrieve_context_package
from app.intelligence.compression import retrieval_cache
from app.models.context import ContextRecord
from app.models.enums import ContextType, MemberRole, SourceType, VerificationStatus
from app.models.graph import Branch
from app.models.identity import Repository
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org

DATASET_PATH = Path(__file__).parent / "fixtures" / "eval_dataset.json"


def test_production_rejects_openai_compat_without_api_key() -> None:
    with pytest.raises(ValidationError, match="EMBEDDING_API_KEY is required"):
        Settings(
            env="production",
            session_secret="s" * 40,
            cookie_secure=True,
            embedding_provider="openai_compat",
            embedding_api_key="",
        )


async def test_golden_retrieval_recall_mrr_branch_isolation_and_warnings(
    db_session: AsyncSession,
) -> None:
    retrieval_cache.clear()
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    user, org, _ = await create_user_with_org(db_session, username="gold-u1", org_slug="gold-org")
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="9901",
        owner="gold-org",
        name="golden",
        full_name="gold-org/golden",
        default_branch="main",
    )
    db_session.add(repo)
    await db_session.flush()
    db_session.add_all(
        [
            Branch(organization_id=org.id, repository_id=repo.id, name="main"),
            Branch(organization_id=org.id, repository_id=repo.id, name="feature/billing"),
        ]
    )
    await db_session.commit()

    actor = ActorContext(kind="user", user_id=user.id, org_roles={org.id: MemberRole.OWNER})
    id_by_key: dict[str, str] = {}
    for row in data["records"]:
        rec, _ = await create_context_record(
            db_session,
            actor=actor,
            repository=repo,
            branch_name=row["branch"],
            context_type=ContextType(row["type"]),
            title=row["title"],
            content=row["content"],
            structured_payload={},
            source_type=SourceType.DEVELOPER,
            source_reference=row["ref"],
            requested_status=VerificationStatus(row["status"]),
        )
        if row["invalidated_by"]:
            db_rec = (
                await db_session.execute(select(ContextRecord).where(ContextRecord.id == rec.id))
            ).scalar_one()
            db_rec.invalidated_by_commit = row["invalidated_by"]
            await db_session.commit()
        id_by_key[row["key"]] = str(rec.id)

    hits = 0
    total_expected = 0
    mrr_sum = 0.0
    mrr_count = 0
    branch_leaks = 0
    missed_warnings = 0

    for case in data["queries"]:
        pkg = await retrieve_context_package(
            db_session,
            actor=actor,
            repository=repo,
            branch_name=case["branch"],
            commit_sha=None,
            task=case["query"],
            files=[],
            symbols=[],
            max_items=5,
            use_cache=False,
        )
        returned_ids = [item["id"] for item in pkg["items"]]

        for forbidden_key in case.get("forbidden", []):
            if id_by_key[forbidden_key] in returned_ids:
                branch_leaks += 1

        expected_keys = case.get("expected", [])
        if expected_keys:
            expected_ids = {id_by_key[k] for k in expected_keys}
            total_expected += len(expected_ids)
            hits += len(expected_ids.intersection(returned_ids))
            mrr_count += 1
            for rank, rid in enumerate(returned_ids, start=1):
                if rid in expected_ids:
                    mrr_sum += 1.0 / rank
                    break

        expected_warning = case.get("expect_warning")
        if expected_warning and not any(expected_warning in w for w in pkg["warnings"]):
            missed_warnings += 1
            summary = [
                (i["title"], i["verification_status"], i["freshness_status"]) for i in pkg["items"]
            ]
            raise AssertionError(
                f"Missed '{expected_warning}' warning for query={case['query']!r}; "
                f"warnings={pkg['warnings']!r}; items={summary!r}"
            )

    recall_at_5 = hits / total_expected
    mrr = mrr_sum / mrr_count
    assert recall_at_5 >= 0.85, f"Recall@5={recall_at_5:.2f}"
    assert mrr >= 0.75, f"MRR={mrr:.2f}"
    assert branch_leaks == 0, f"Cross-branch leakage detected: {branch_leaks}"
    assert missed_warnings == 0, f"Missed invalidated/conflicted warnings: {missed_warnings}"
