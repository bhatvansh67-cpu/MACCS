# Phase 4: Sync, Invalidation & Impact - Context

**Gathered:** 2026-12-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver incremental commit and same-repo pull-request synchronization (`REQ-016`, `REQ-042`, `REQ-047`), cross-commit TS/JS entity diffing, NetworkX downstream dependency impact traversal (`REQ-044`, `REQ-045`), commit-relative freshness evaluation (`REQ-021`, `REQ-043`, `REQ-046`), per-actor/per-task impact warning acknowledgement across unlimited concurrent developers and agents (`REQ-070`, `REQ-083`, `NFR-006`), and a parameterized `N`-user / `M`-agent E2E MVP Gate proof suite in CI.

</domain>

<decisions>
## Implementation Decisions

### Incremental Sync & AST Diffing
- **D-01:** Use **Snapshot SHA-256 diff + parent AST reuse** without requiring a local `git` binary: fetch the target commit snapshot once (GitHub tarball or local directory), hash file bytes (`content_sha256`), re-parse only added/modified TS/JS files with Tree-sitter, clone unchanged `CodeEntity` definitions from the prior indexed commit (`parent_sha`), re-resolve import/re-export edges across the commit's file set, and persist a `ChangeSet(commit_sha, parent_sha, changed_file_paths, changed_entity_ids)` row.
- **D-02:** Persist `content_sha256` inside `CodeEntity.metadata_json` (for both `file` and symbol entities) alongside `signature` so cross-commit diffing deterministically distinguishes untouched entities, body-only edits (`signature` identical, `content_sha256` changed), and signature/structural changes or deletions (`signature` changed or `stable_key` absent).
- **D-03:** Reconcile merge commits and force-pushes deterministically: compare the incoming target snapshot against the branch's prior `last_indexed_commit_sha` (or explicit `parent_sha` when indexed) if present in `code_entities`, falling back cleanly to a full snapshot parse when no indexed baseline exists, and advance `Branch.last_indexed_commit_sha` / `Repository.last_indexed_commit` atomically at transaction commit.

### GitHub PR Webhooks & Branch Isolation
- **D-04:** Handle `pull_request` webhook actions `opened`, `synchronize`, and `reopened` for **same-repository PRs** (`pull_request.head.repo.id == pull_request.base.repo.id`), enqueueing incremental sync of `pull_request.head.sha` under `pull_request.head.ref` (using prior `head.ref` watermark or `pull_request.base.sha` as diff baseline); ignore untrusted external fork PRs (`head.repo.id != base.repo.id`) with delivery status `"ignored_fork_pr"`.
- **D-05:** Enforce branch isolation (`REQ-046`): evaluate freshness, checkpoints, and impact warnings relative to the requested branch's `last_indexed_commit_sha` without leaking feature-branch mutations onto default-branch state.

### Impact Graph & Freshness State Machine
- **D-06:** Add `networkx` to `backend/pyproject.toml` (`uv.lock`) and construct an in-memory `nx.DiGraph` from persisted `code_entities` and `dependency_edges` (`imports`, `reexports`, `defines`) to run reverse-dependency BFS up to configurable `max_depth=3` hops (`Settings.impact_max_depth = 3`).
- **D-07:** Apply tiered commit-relative `freshness_status` rules (`REQ-021`, `REQ-043`) without erasing `verification_status`:
  1. Linked symbol/file **deleted** or **signature changed** -> mark direct `ContextRecord.invalidated_by_commit = commit_sha` (`freshness_status = invalidated`); emit `ImpactResult(severity="high")` with `evidence_path` for downstream dependents up to `max_depth=3` hops (`freshness_status = needs_revalidation`).
  2. Linked symbol/file **body-only edit** (`signature` unchanged, `content_sha256` changed) -> emit `ImpactResult(severity="warning")` for direct entity and 1-hop importers; linked contexts/checkpoints evaluate to `needs_revalidation` (hops > 1 remain `current`).
  3. All linked `stable_key`s exist at target commit with identical `content_sha256` and no unacknowledged `ImpactResult` -> `freshness_status = current`.
  4. Context records superseded by a newer record (`supersedes_id` references them) -> `freshness_status = historical`; unindexed target commit or unlinked records -> `freshness_status = unknown`.
- **D-08:** Resolve `ContextEntityLink`, `CheckpointEntityLink`, and `TaskEntityLink` across commits via `CodeEntity.stable_key` (and `file_path`), and replace prior `TaskEntityLink` rows for `(repository_id, task_id)` whenever `save_checkpoint()` supersedes a checkpoint so obsolete links never produce false impact hits.

### Warnings, Multi-Actor Acknowledgement & UI Surface
- **D-09:** Track acknowledgements per actor/task via a new `impact_acknowledgements` table in Alembic migration `0002_impact_acknowledgements` (`id`, `organization_id`, `repository_id`, `impact_result_id`, `actor_user_id`, `actor_agent_id`, `task_id`, `acknowledged_at`) so any number of concurrent developers (`N`) and agents (`M`) acknowledge impact warnings independently without hiding warnings from other agents or teammates — **Reversibility:** `costly` — adds Alembic migration `0002_impact_acknowledgements` (cleanly reversible via `downgrade` before prod data relies on per-actor ack rows).
- **D-10:** Use pull-based warning delivery across REST and MCP in Phase 4 (deferring SSE/WebSockets/outbound webhooks to Phase 6 `REQ-048`/`REQ-085`): expose `GET /api/v1/impact/{repository_id}` (filterable by `branch`, `commit_sha`, `task_id`, `agent_id`, `unacknowledged_only`) and `POST /api/v1/impact/{impact_id}/acknowledge` (accepting optional `task_id`), wire live MCP `analyze_change_impact`, `acknowledge_impact_warning`, and `check_context_freshness` in `backend/app/integrations/mcp/server.py`, and inject unacknowledged impact warnings + evidence paths into `POST /api/v1/contexts/retrieve` and `POST /api/v1/checkpoints/recover`.
- **D-11:** Surface commit-relative `freshness_status` badges alongside `verification_status` and an Impact Warnings panel (showing affected entity, evidence path, severity, and per-user Acknowledge button) on `frontend/src/app/repos/[id]/page.tsx`.

### Multi-User / Multi-Agent (`N` × `M`) MVP Gate E2E Proof
- **D-12:** Do not hardcode or cap collaboration to 2 users or 2 agents: build a parameterized `N`-user / `M`-agent E2E proof harness in `backend/tests/test_mvp_gate_e2e.py` (exercising >=3 concurrent users/agents across shared and transitive TS dependencies via real FastMCP tools + signed HMAC GitHub webhooks + worker `process_one_job()`), verifying independent per-agent warning isolation/acknowledgement, context refresh, checkpoint drift recovery, untrusted-data framing (`NFR-006`), and `retrieval_events` token telemetry on both SQLite and CI `postgres:17-alpine`.

### the agent's Discretion
- Exact SQL query batching for `stable_key` joins across `code_entities` and `context_entity_links` (keep dialect-portable across PostgreSQL 17 and `aiosqlite`).
- Exact Tailwind badge styling on `frontend/src/app/repos/[id]/page.tsx` (follow non-color text label rules from `NFR-010`).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product & Technical Specifications
- `Shared_Context_Intelligence_PRD.md` §6.4, §7.5, §8, §16 — Cross-agent change propagation, sync/impact requirements (`FR-040`–`FR-048`), MVP proof scenario, and Definition of Done.
- `Shared_Context_Intelligence_TRD.md` §6.2, §9, §10.2, §11.1, §12.1, §13.2, §18.3 — Incremental indexing, change impact & freshness engine, checkpoint recovery drift detection, REST/MCP contracts, and E2E test flow.

### Planning & Prior Phase Context
- `.planning/PROJECT.md` — Locked Stage 0 architecture principles (`verification_status` vs `freshness_status`, deterministic-first MVP, untrusted content posture).
- `.planning/REQUIREMENTS.md` — `REQ-016`, `REQ-021`, `REQ-042`–`REQ-047`, `REQ-070`, `REQ-083`, `NFR-001`–`NFR-006`, `NFR-010`.
- `.planning/ROADMAP.md` — Phase 4 scope and MVP Gate criteria.
- `.planning/phases/02-github-and-indexing/02-CONTEXT.md` — Snapshot safety limits, webhook HMAC idempotency, Tree-sitter TS/JS entity/edge conventions.
- `.planning/phases/03-context-checkpoints-mcp/03-CONTEXT.md` — Context immutability, human-only verification, checkpoint `(repo, branch, task_id)` keying, thin FastMCP architecture.

### Contracts
- `contracts/mcp/README.md` — Published MCP tools (`analyze_change_impact`, `acknowledge_impact_warning`, `check_context_freshness`) and resources.
- `contracts/events/README.md` — Webhook and indexing job payload contracts.
- `contracts/openapi/openapi.json` — Exported `/api/v1` OpenAPI snapshot (must be regenerated and verified clean in CI).

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `backend/app/intelligence/parsers/ts_js.py` (`parse_ts_js_snapshot`, `resolve_import`): Already extracts deterministic `stable_key` (`file:...`, `class:...`, `method:...`, `interface:...`, `type:...`, `function:...`, `export:...`), `signature`, and `imports`/`reexports`/`defines` edges; can be refactored to parse per-file and attach `content_sha256` to `metadata_json`.
- `backend/app/intelligence/snapshot.py` (`SnapshotBundle`, `load_tarball_snapshot`, `load_directory_snapshot`, `scan_for_secrets`): Safe archive/dir extraction + secret filtering already returns normalized POSIX `rel_path -> bytes`.
- `backend/app/domain/indexing/queue.py` (`enqueue_indexing_job`, `claim_next_job`): Supports `job_type` and `payload_json` with idempotency keys (`{repo_id}:{branch}:{commit}:{job_type}`).
- `backend/tests/fixtures/sample_ts_repo`: Ready-made TS/TSX/JS fixture (`src/auth/service.ts` -> `src/auth/index.ts` -> `src/dashboard/StatusBanner.tsx` via `@/auth` `tsconfig.json` alias).

### Established Patterns
- Centralized AuthZ (`backend/app/core/permissions.py`): Every new `/api/v1/impact/*` route and service method must enforce `ActorContext` (`require_repo_access`) and return `404` for cross-tenant UUIDs.
- Dialect portability: Queries must pass on both `aiosqlite` (fast local pytest) and `postgresql+psycopg` (`postgres:17-alpine` in `.github/workflows/ci.yml`).
- Thin MCP adapter (`backend/app/integrations/mcp/server.py`): Zero business logic in `FastMCP` tools — every tool delegates over HTTP (`httpx` / `ASGITransport`) with `Bearer maccs_ak_` auth to `/api/v1/*`.

### Integration Points
- `backend/app/api/v1/webhooks.py`: Add `pull_request` branch (`opened`, `synchronize`, `reopened`, same-repo check) and pass `before` / `base.sha` parent hints into job payload.
- `backend/app/domain/indexing/service.py`: Upgrade `index_repository_snapshot` to compute file `content_sha256` diffs against prior indexed commit, reuse unchanged file AST entities, persist `ChangeSet`, invoke NetworkX impact analysis, and mark hard-invalidated `ContextRecord.invalidated_by_commit`.
- `backend/app/domain/context/service.py` & `backend/app/domain/checkpoints/service.py`: Replace `compute_baseline_freshness` with graph/commit-aware freshness evaluator, deduplicate `TaskEntityLink` rows on checkpoint save, and surface unacknowledged actor/task impact warnings in retrieve & recover responses.
- `backend/app/api/v1/router.py` & `backend/app/integrations/mcp/server.py`: Mount new `impact.py` router (`/api/v1/impact/...`) and replace Phase 3 stubs in `analyze_change_impact`, `acknowledge_impact_warning`, and `check_context_freshness`.
- `frontend/src/app/repos/[id]/page.tsx` & `frontend/src/lib/api.ts`: Render `freshness_status` and unacknowledged impact warnings with an Acknowledge button.

</code_context>

<specifics>
## Specific Ideas

- Multi-developer / multi-agent collaboration must **never** be limited or hardcoded to 2 users or 2 agents — both the acknowledgement data model (`impact_acknowledgements` per actor/task) and the MVP Gate E2E test harness (`N` users × `M` agents) must support arbitrary concurrent team members and agents on the same repository.
- All retrieved context, impact evidence paths, and checkpoint fields remain framed/treated strictly as untrusted project data (`NFR-006`).

</specifics>

<deferred>
## Deferred Ideas

- Real-time push notifications (SSE / WebSockets) and outbound agent webhook subscriptions (`REQ-048`, `REQ-085`) — deferred to Phase 6.
- External fork PR indexing (sandboxed untrusted PR context isolation) — deferred post-MVP.
- `pgvector` semantic similarity, compression, and token-budget eviction (`REQ-053`–`REQ-059`) — Phase 5.
- Interactive Cytoscape.js dependency graph visualization (`REQ-071`) — Phase 6.

</deferred>

---

*Phase: 04-sync-invalidation-and-impact*
*Context gathered: 2026-12-30*
