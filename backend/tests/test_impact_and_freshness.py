"""Wave 2 tests: NetworkX 0-1 hop traversal, tiered freshness, per-actor ack survival."""

from pathlib import Path
from uuid import uuid4

from app.core.permissions import ActorContext
from app.domain.checkpoints.service import recover_checkpoint_summary, save_checkpoint
from app.domain.context.service import create_context_record, retrieve_context_package
from app.domain.impact.service import (
    UNTRUSTED_DATA_NOTICE,
    acknowledge_impact,
    evaluate_context_freshness_batch,
    list_impact_warnings,
)
from app.domain.indexing.service import index_repository_snapshot
from app.intelligence.impact import (
    EntityDiff,
    compute_downstream_impacts,
)
from app.intelligence.snapshot import load_directory_snapshot
from app.models.enums import (
    ContextType,
    EdgeType,
    FreshnessStatus,
    MemberRole,
    SourceType,
    VerificationStatus,
)
from app.models.graph import ImpactAcknowledgement, ImpactResult, TaskEntityLink
from app.models.identity import Agent, Repository
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


def _write(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def test_networkx_reverse_traversal_depths_cycles_and_sibling_isolation() -> None:
    edges = [
        ("file:a.ts", "file:b.ts", EdgeType.IMPORTS),
        ("file:b.ts", "file:c.ts", EdgeType.REEXPORTS),
        ("file:c.ts", "file:d.ts", EdgeType.IMPORTS),
        ("file:d.ts", "file:e.ts", EdgeType.IMPORTS),
        ("file:b.ts", "file:a.ts", EdgeType.IMPORTS),  # cycle
    ]
    symbols = {
        "file:a.ts": ["function:a.ts:changed", "function:a.ts:sibling"],
        "file:b.ts": ["function:b.ts:useB"],
        "file:c.ts": ["function:c.ts:useC"],
        "file:d.ts": ["function:d.ts:useD"],
        "file:e.ts": ["function:e.ts:useE"],
    }

    sig_hits = compute_downstream_impacts(
        reverse_file_edges=edges,
        symbols_by_file=symbols,
        diffs=[EntityDiff("function:a.ts:changed", "signature_changed", "file:a.ts")],
        max_depth=3,
    )
    assert "function:a.ts:sibling" not in sig_hits
    assert sig_hits["file:b.ts"].hop_distance == 1
    assert sig_hits["file:c.ts"].hop_distance == 2
    assert sig_hits["file:d.ts"].hop_distance == 3
    assert sig_hits["file:d.ts"].severity == "high"
    assert "file:e.ts" not in sig_hits

    body_hits = compute_downstream_impacts(
        reverse_file_edges=edges,
        symbols_by_file=symbols,
        diffs=[EntityDiff("function:a.ts:changed", "body_changed", "file:a.ts")],
        max_depth=3,
    )
    assert body_hits["file:b.ts"].severity == "warning"
    assert body_hits["file:b.ts"].hop_distance == 1
    assert "file:c.ts" not in body_hits


async def test_tiered_freshness_task_link_replacement_and_per_actor_acks(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    user1, org, _ = await create_user_with_org(db_session, username="imp-u1", org_slug="imp-org")
    agent1 = Agent(organization_id=org.id, name="agent-1")
    agent2 = Agent(organization_id=org.id, name="agent-2")
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="777",
        owner="imp-org",
        name="core",
        full_name="imp-org/core",
        default_branch="main",
    )
    db_session.add_all([agent1, agent2, repo])
    await db_session.commit()

    actor_u1 = ActorContext(kind="user", user_id=user1.id, org_roles={org.id: MemberRole.OWNER})
    actor_a1 = ActorContext(
        kind="agent",
        agent_id=agent1.id,
        org_roles={org.id: MemberRole.MEMBER},
        scopes=frozenset({"*"}),
    )
    actor_a2 = ActorContext(
        kind="agent",
        agent_id=agent2.id,
        org_roles={org.id: MemberRole.MEMBER},
        scopes=frozenset({"*"}),
    )

    v1_dir = _write(
        tmp_path / "v1",
        {
            "src/a.ts": "export function alpha(x: string): string { return x; }\n",
            "src/b.ts": (
                "import { alpha } from './a';\n"
                "export function beta(): string { return alpha('1'); }\n"
            ),
        },
    )
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="v1" + "0" * 38,
        bundle=load_directory_snapshot(v1_dir),
    )

    ctx, _ = await create_context_record(
        db_session,
        actor=actor_u1,
        repository=repo,
        branch_name="main",
        context_type=ContextType.ARCHITECTURE_DECISION,
        title="Alpha contract",
        content="alpha accepts string",
        structured_payload={},
        source_type=SourceType.DEVELOPER,
        source_reference="doc/alpha",
        requested_status=VerificationStatus.VERIFIED,
        related_files=["src/a.ts"],
        related_symbols=["alpha"],
    )

    # Checkpoint initially touches both src/a.ts and src/b.ts, then supersedes to src/b.ts only.
    await save_checkpoint(
        db_session,
        actor=actor_a1,
        repository=repo,
        branch_name="main",
        commit_sha="v1" + "0" * 38,
        task_id="T1",
        task_title="Task 1",
        task_objective="Touch a and b",
        modified_files=["src/a.ts", "src/b.ts"],
    )
    await save_checkpoint(
        db_session,
        actor=actor_a1,
        repository=repo,
        branch_name="main",
        commit_sha="v1" + "0" * 38,
        task_id="T1",
        task_title="Task 1 updated",
        task_objective="Touch b only",
        modified_files=["src/b.ts"],
    )
    tel_rows = (
        (
            await db_session.execute(
                select(TaskEntityLink).where(
                    TaskEntityLink.repository_id == repo.id, TaskEntityLink.task_id == "T1"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(tel_rows) > 0

    # Body-only edit -> needs_revalidation, verification_status stays VERIFIED.
    v2_dir = _write(
        tmp_path / "v2",
        {
            "src/a.ts": "export function alpha(x: string): string { return x.trim(); }\n",
            "src/b.ts": (
                "import { alpha } from './a';\n"
                "export function beta(): string { return alpha('1'); }\n"
            ),
        },
    )
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="v2" + "0" * 38,
        bundle=load_directory_snapshot(v2_dir),
        baseline_sha="v1" + "0" * 38,
    )
    f_v2 = await evaluate_context_freshness_batch(
        db_session, repository=repo, records=[ctx], branch_name="main", actor=actor_a1
    )
    assert f_v2[ctx.id] == FreshnessStatus.NEEDS_REVALIDATION
    await db_session.refresh(ctx)
    assert ctx.verification_status == VerificationStatus.VERIFIED

    # Breaking signature change -> invalidated.
    v3_dir = _write(
        tmp_path / "v3",
        {
            "src/a.ts": "export function alpha(x: number): number { return x; }\n",
            "src/b.ts": (
                "import { alpha } from './a';\n"
                "export function beta(): string { return alpha('1'); }\n"
            ),
        },
    )
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="v3" + "0" * 38,
        bundle=load_directory_snapshot(v3_dir),
        baseline_sha="v2" + "0" * 38,
    )
    pkg = await retrieve_context_package(
        db_session,
        actor=actor_a1,
        repository=repo,
        branch_name="main",
        commit_sha=None,
        task="alpha",
        files=["src/a.ts"],
        symbols=["alpha"],
    )
    assert pkg["untrusted_data"] is True
    assert pkg["trust_notice"] == UNTRUSTED_DATA_NOTICE
    assert pkg["items"][0]["freshness_status"] == FreshnessStatus.INVALIDATED.value
    assert pkg["items"][0]["verification_status"] == VerificationStatus.VERIFIED.value
    assert pkg["items"][0]["match_reason"] == "exact_entity"
    assert len(pkg["impact_warnings"]) > 0

    cp_rec = await recover_checkpoint_summary(
        db_session, actor=actor_a1, repository=repo, branch_name="main", task_id="T1"
    )
    assert cp_rec is not None
    assert cp_rec["untrusted_data"] is True
    assert cp_rec["needs_revalidation"] is True

    # Per-actor & IS NULL-safe acknowledgement isolation + survival across re-index.
    warnings_a1 = await list_impact_warnings(
        db_session, actor=actor_a1, repository=repo, branch_name="main", unacknowledged_only=True
    )
    assert len(warnings_a1) > 0
    target_ir_id = uuid4()
    target_ir_id = (
        (
            await db_session.execute(
                select(ImpactResult.id).where(
                    ImpactResult.repository_id == repo.id,
                    ImpactResult.commit_sha == "v3" + "0" * 38,
                )
            )
        )
        .scalars()
        .first()
    )
    assert target_ir_id is not None

    _ir, ack1 = await acknowledge_impact(
        db_session, actor=actor_a1, impact_id=target_ir_id, task_id=None
    )
    _ir2, ack2 = await acknowledge_impact(
        db_session, actor=actor_a1, impact_id=target_ir_id, task_id=None
    )
    assert ack1.id == ack2.id

    warnings_a2 = await list_impact_warnings(
        db_session, actor=actor_a2, repository=repo, branch_name="main", unacknowledged_only=True
    )
    assert any(w["id"] == str(target_ir_id) for w in warnings_a2)

    # Re-indexing v3 preserves ImpactResult.id and child ImpactAcknowledgement rows.
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="v3" + "0" * 38,
        bundle=load_directory_snapshot(v3_dir),
        baseline_sha="v2" + "0" * 38,
    )
    surviving_acks = (
        (
            await db_session.execute(
                select(ImpactAcknowledgement).where(
                    ImpactAcknowledgement.impact_result_id == target_ir_id
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(surviving_acks) == 1
