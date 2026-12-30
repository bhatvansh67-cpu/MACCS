"""Wave 1 tests: incremental SHA-256 AST reuse, declaration signatures, PR & fork guard."""

import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import patch

from app.core.config import get_settings
from app.core.database import get_db
from app.domain.indexing import service as indexing_service
from app.domain.indexing.service import index_repository_snapshot
from app.intelligence.parsers import ts_js
from app.intelligence.snapshot import load_directory_snapshot
from app.main import create_app
from app.models.graph import Branch, ChangeSet, CodeEntity
from app.models.identity import Repository
from app.models.ops import IndexingJob
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.conftest import create_user_with_org


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _write(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def test_declaration_signatures_distinguish_interface_and_body_edits() -> None:
    v1_src = (
        b"export interface SessionUser {\n  id: string;\n}\n"
        b"export function greet(\n  user: SessionUser,\n): string {\n"
        b"  return user.id;\n}\n"
    )
    v2_body = (
        b"export interface SessionUser {\n  id: string;\n}\n"
        b"export function greet(\n  user: SessionUser,\n): string {\n"
        b"  return user.id.trim();\n}\n"
    )
    v3_sig = (
        b"export interface SessionUser {\n  id: string;\n  role: string;\n}\n"
        b"export function greet(\n  user: SessionUser,\n  prefix: string,\n): string {\n"
        b"  return prefix + user.id;\n}\n"
    )

    e1 = {
        e.stable_key: e
        for e in ts_js.parse_ts_js_file(
            "src/a.ts", v1_src, language_name="typescript", grammar_key="ts"
        )[0]
    }
    e2 = {
        e.stable_key: e
        for e in ts_js.parse_ts_js_file(
            "src/a.ts", v2_body, language_name="typescript", grammar_key="ts"
        )[0]
    }
    e3 = {
        e.stable_key: e
        for e in ts_js.parse_ts_js_file(
            "src/a.ts", v3_sig, language_name="typescript", grammar_key="ts"
        )[0]
    }

    assert e1["function:src/a.ts:greet"].signature == e2["function:src/a.ts:greet"].signature
    assert (
        e1["function:src/a.ts:greet"].metadata_json["content_sha256"]
        != e2["function:src/a.ts:greet"].metadata_json["content_sha256"]
    )
    assert (
        e1["interface:src/a.ts:SessionUser"].signature
        != e3["interface:src/a.ts:SessionUser"].signature
    )
    assert e1["function:src/a.ts:greet"].signature != e3["function:src/a.ts:greet"].signature


async def test_incremental_sha256_diff_reuses_parent_ast_and_isolates_branch(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    _user, org, _sess = await create_user_with_org(
        db_session, username="sync-alice", org_slug="sync-org"
    )
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="101",
        owner="sync-org",
        name="demo",
        full_name="sync-org/demo",
        default_branch="main",
    )
    db_session.add(repo)
    await db_session.commit()

    v1 = _write(
        tmp_path / "v1",
        {
            "src/auth.ts": "export interface User { id: string; }\n",
            "src/util.ts": "export function fmt(x: string): string { return x; }\n",
            "src/app.ts": "import { User } from './auth';\nexport const u: User = { id: '1' };\n",
        },
    )
    cov1 = await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="main",
        commit_sha="c1" + "0" * 38,
        bundle=load_directory_snapshot(v1),
    )
    assert cov1["files_reparsed"] == 3
    assert cov1["files_reused"] == 0

    v2 = _write(
        tmp_path / "v2",
        {
            "src/auth.ts": "export interface User { id: string; email: string; }\n",
            "src/util.ts": "export function fmt(x: string): string { return x; }\n",
            "src/app.ts": "import { User } from './auth';\nexport const u: User = { id: '1' };\n",
        },
    )
    reparsed_paths: list[str] = []
    real_parse = ts_js.parse_ts_js_file

    def _spy(rel_path: str, content: bytes, *, language_name: str, grammar_key: str):
        reparsed_paths.append(rel_path)
        return real_parse(rel_path, content, language_name=language_name, grammar_key=grammar_key)

    with patch.object(indexing_service, "parse_ts_js_file", side_effect=_spy):
        cov2 = await index_repository_snapshot(
            db_session,
            organization_id=org.id,
            repository_id=repo.id,
            branch_name="main",
            commit_sha="c2" + "0" * 38,
            bundle=load_directory_snapshot(v2),
            parent_shas=["c1" + "0" * 38],
        )
    assert reparsed_paths == ["src/auth.ts"]
    assert cov2["files_reused"] == 2
    assert cov2["files_reparsed"] == 1

    # Feature branch does not overwrite Repository.last_indexed_commit.
    await index_repository_snapshot(
        db_session,
        organization_id=org.id,
        repository_id=repo.id,
        branch_name="feature/x",
        commit_sha="f1" + "0" * 38,
        bundle=load_directory_snapshot(v2),
        baseline_sha="c2" + "0" * 38,
    )
    await db_session.refresh(repo)
    assert repo.last_indexed_commit == "c2" + "0" * 38

    # Parent commit CodeEntity rows remain intact.
    c1_ents = (
        (
            await db_session.execute(
                select(CodeEntity).where(
                    CodeEntity.repository_id == repo.id,
                    CodeEntity.commit_sha == "c1" + "0" * 38,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(c1_ents) > 0

    # Zero-diff idempotent re-index keeps ChangeSet count at 1 per commit.
    cs_rows = (
        (
            await db_session.execute(
                select(ChangeSet).where(
                    ChangeSet.repository_id == repo.id,
                    ChangeSet.commit_sha == "c2" + "0" * 38,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(cs_rows) == 1
    assert cs_rows[0].changed_file_paths == ["src/auth.ts"]


async def test_pull_request_same_repo_isolation_and_fork_ignore(
    db_session: AsyncSession, monkeypatch
) -> None:
    secret = "whsec-phase4-test"
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", secret)
    get_settings.cache_clear()

    _user, org, _sess = await create_user_with_org(
        db_session, username="pr-alice", org_slug="pr-org"
    )
    repo = Repository(
        organization_id=org.id,
        provider="github",
        provider_repo_id="555",
        owner="pr-org",
        name="api",
        full_name="pr-org/api",
        default_branch="main",
    )
    db_session.add(repo)
    await db_session.commit()
    repo_id = repo.id

    app = create_app()

    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. External fork PR -> ignored_fork_pr, zero jobs.
        fork_body = json.dumps(
            {
                "action": "opened",
                "pull_request": {
                    "head": {"ref": "patch", "sha": "a" * 40, "repo": {"id": 9999}},
                    "base": {"ref": "main", "sha": "b" * 40, "repo": {"id": 555}},
                },
            }
        ).encode()
        r_fork = await ac.post(
            "/api/v1/webhooks/github",
            content=fork_body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "del-fork-1",
                "X-Hub-Signature-256": _sign(secret, fork_body),
            },
        )
        assert r_fork.status_code == 200
        assert r_fork.json()["status"] == "ignored_fork_pr"

        # 2. Same-repo PR -> enqueues incremental_sync on head.ref.
        pr_body = json.dumps(
            {
                "action": "synchronize",
                "pull_request": {
                    "head": {"ref": "feature/pr-1", "sha": "c" * 40, "repo": {"id": 555}},
                    "base": {"ref": "main", "sha": "b" * 40, "repo": {"id": 555}},
                },
            }
        ).encode()
        r_pr = await ac.post(
            "/api/v1/webhooks/github",
            content=pr_body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "del-pr-1",
                "X-Hub-Signature-256": _sign(secret, pr_body),
            },
        )
        assert r_pr.status_code == 200
        assert r_pr.json()["status"] == "processed"
        assert r_pr.json()["job_id"] is not None

        # 3. Duplicate replay.
        r_dup = await ac.post(
            "/api/v1/webhooks/github",
            content=pr_body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": "del-pr-1",
                "X-Hub-Signature-256": _sign(secret, pr_body),
            },
        )
        assert r_dup.json()["status"] == "duplicate"

    jobs = (await db_session.execute(select(IndexingJob))).scalars().all()
    assert len(jobs) == 1
    assert jobs[0].job_type == "incremental_sync"
    assert jobs[0].branch_name == "feature/pr-1"
    assert jobs[0].payload_json.get("base_sha") == "b" * 40

    pr_branch = (
        await db_session.execute(
            select(Branch).where(Branch.repository_id == repo_id, Branch.name == "feature/pr-1")
        )
    ).scalar_one()
    assert pr_branch.latest_commit_sha == "c" * 40
    get_settings.cache_clear()
