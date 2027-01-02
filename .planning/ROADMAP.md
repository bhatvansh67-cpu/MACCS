# Roadmap: MACCS — Shared Context Intelligence (SCI)

## Overview

Maps TRD §20 (Phases 1–7) and PRD §14 (Releases R0–R4) cleanly, with the **MVP Gate at Phase 4**.

## Phases

- [x] **Phase 1: Foundation & Contracts** - Verify GA stack, scaffold monorepo, Docker Compose, DB schema, Auth & AuthZ
- [x] **Phase 2: GitHub & TS/JS Indexing** - GitHub App, webhook receiver, job worker, Tree-sitter TS/JS parser & import graph
- [x] **Phase 3: Shared Context, Checkpoints & MCP** - Context CRUD/history, exact+FTS retrieval, checkpoints (`task_id`), REST `/api/v1`, MCP (HTTP+stdio), minimal UI
- [x] **Phase 4: Sync, Invalidation & Impact** - Incremental diffing (incl. merges/force-push & same-repo PRs), NetworkX traversal, freshness engine, per-actor/task warnings & N-user/M-agent MVP Gate E2E
- [x] **Phase 5: Context Optimization & Evals** - Add `pgvector` + configurable embeddings, ranking, dedup, compression, budgets, delta/cache, eval suite
- [x] **Phase 6: Visual Intelligence & Analytics** - Cytoscape.js bounded subgraph UI, conflict resolution, context health & token analytics
- [x] **Phase 7: Hardening & Production v1** - SCIP for TS, audit/retention/deletion, security & prompt-injection review, load tests, backups, runbooks
- [x] **Phase 8: Local Dev Experience & Self-Serve Onboarding** - Dev login & providers endpoint, rich indexed demo seed, `local://` worker indexing, self-serve Connect Repo form
- [x] **Phase 9: Zero-Friction UX & Automatic Agent Flow** - GitHub repo dropdown picker, 1-click Copy MCP Config + lightweight OAuth discovery, automatic agent rules (`AGENTS.md` / `CLAUDE.md` / `maccs.mdc`)

## Phase Summary

| Phase | PRD Release | Goal | Key Requirements | Gate / Milestone |
|---|---|---|---|---|
| **1. Foundation & Contracts** | R0 | Verify GA stack, scaffold monorepo, Docker Compose, DB schema, Auth & AuthZ | `REQ-001`, `REQ-003`, `REQ-004`, `REQ-005`, `REQ-006` (base), `NFR-001`, `NFR-003`, `NFR-008`, `NFR-009` | Fresh migrations + cross-tenant isolation tests pass |
| **2. GitHub & TS/JS Indexing** | R0 | GitHub App, webhook receiver, job worker, Tree-sitter TS/JS parser & import graph | `REQ-002`, `REQ-010`–`REQ-015`, `REQ-017`, `REQ-040`, `REQ-041`, `NFR-002`, `NFR-004`, `NFR-005` | Repo indexed at commit SHA; **100%** webhook replay idempotency |
| **3. Shared Context, Checkpoints & MCP** | R1 | Context CRUD/history, exact+FTS retrieval, checkpoints (`task_id`), REST `/api/v1`, MCP (HTTP+stdio), minimal UI | `REQ-020`–`REQ-024`, `REQ-030`–`REQ-035`, `REQ-050`–`REQ-052`, `REQ-070`, `REQ-080`–`REQ-084` | Agents A & B connect via MCP, share context, save & recover checkpoints |
| **4. Sync, Invalidation & Impact** | R2 | Incremental diffing (incl. merges/force-push), NetworkX traversal, freshness engine, warnings | `REQ-016`, `REQ-021`, `REQ-042`–`REQ-047`, `REQ-070`, `REQ-083`, `NFR-006` | **MVP GATE:** Multi-user / multi-agent (`N` × `M`) E2E proof scenario passes in CI |
| **5. Context Optimization & Evals** | R3 | Add `pgvector` + configurable embeddings, ranking, dedup, compression, budgets, delta/cache, eval suite | `REQ-053`–`REQ-059`, `NFR-007` | Proven token reduction vs. defined baseline with no quality regression |
| **6. Visual Intelligence & Analytics** | R4 | Cytoscape.js bounded subgraph UI, conflict resolution, context health & token analytics | `REQ-025`–`REQ-027`, `REQ-036`, `REQ-071`–`REQ-074`, `REQ-048`, `REQ-085` | Graph usable at few-thousand nodes; Playwright E2E + a11y green |
| **7. Hardening & Production v1** | R4 | SCIP for TS, audit/retention/deletion, security & prompt-injection review, load tests, backups, runbooks | `REQ-006` (full), `REQ-007`, `REQ-018`, `NFR-010` | All PRD §16 / TRD §23 technical completion checks pass |

---

## Phase Details

### Phase 1: Foundation & Contracts

**Goal**: Verify GA stack, scaffold monorepo, Docker Compose, DB schema, Auth & centralized AuthZ.
**Depends on**: Nothing (first phase)
**Requirements**: [REQ-001, REQ-003, REQ-004, REQ-005, REQ-006, NFR-001, NFR-003, NFR-008, NFR-009]
**Success Criteria** (what must be TRUE):
  1. Fresh Alembic migrations apply and roll back cleanly on PostgreSQL.
  2. GitHub OAuth cookie sessions and hashed `maccs_ak_` agent API keys enforce centralized cross-tenant isolation (`404` across orgs).

**Plans**: 1 plan (complete)

- Pin verified GA compatibility matrix (Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Tree-sitter, MCP SDK, Next.js).
- Scaffold monorepo: `backend/`, `frontend/`, `contracts/{openapi,mcp,events}/`, `docs/`, `infra/`, `scripts/`.
- Minimal Docker Compose: `api`, `worker`, `postgres`, `frontend` + `.env.example`.
- Alembic baseline schema covering full MVP domain.
- GitHub OAuth login flow + scoped agent API key issuance/rotation/revocation + centralized app-layer AuthZ.
- Health/readiness endpoints, OpenTelemetry base instrumentation, CI pipeline (lint, typecheck, pytest, migration check).

### Phase 2: GitHub & TS/JS Indexing

**Goal**: Deliver verified GitHub App webhook intake, durable Postgres job worker, safe snapshot loader with secret scanning, and Tree-sitter TS/JS import graph indexing.
**Depends on**: Phase 1
**Requirements**: [REQ-002, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-017, REQ-040, REQ-041, NFR-002, NFR-004, NFR-005]
**Success Criteria** (what must be TRUE):
  1. Repository snapshots index deterministically at a target commit SHA with secret/binary/symlink guards.
  2. Duplicate webhook deliveries achieve 100% deterministic replay idempotency without duplicate jobs.

**Plans**: 1 plan (complete)

- GitHub App installation, repo selection, and revocation handling.
- Raw webhook receiver (`/api/v1/webhooks/github`): HMAC verification, size limits, unique `delivery_id` persistence, fast `< 1s` ack.
- Postgres-backed job queue + worker loop with bounded exponential backoff & idempotency keys.
- Snapshot fetcher (safe tarball/shallow fetch, max size, symlink & binary guards, secret scanning/redaction filter).
- Tree-sitter analyzer for TypeScript / TSX / JavaScript / JSX: files, exports, classes, functions, methods, static imports/re-exports.
- Coverage & unresolved import tracking; branch `last_indexed_commit` watermark updated only on full stage completion.

### Phase 3: Shared Context, Checkpoints & MCP

**Goal**: Deliver immutable shared context records, exact+FTS retrieval with token telemetry, task checkpoints, full `/api/v1` REST parity, Streamable HTTP + stdio MCP adapter, and minimal Next.js dashboard.
**Depends on**: Phase 2
**Requirements**: [REQ-020, REQ-021, REQ-022, REQ-023, REQ-024, REQ-030, REQ-031, REQ-032, REQ-033, REQ-034, REQ-035, REQ-050, REQ-051, REQ-052, REQ-070, REQ-080, REQ-081, REQ-082, REQ-083, REQ-084]
**Success Criteria** (what must be TRUE):
  1. Agents connect via MCP (Streamable HTTP and stdio) to publish/retrieve context and save/recover checkpoints with write-time secret rejection.
  2. Human-only verification transitions preserve immutable `supersedes_id` history and branch isolation.

**Plans**: 1 plan (complete)

- Context record API & service with immutable versioning (`supersedes_id`), provenance, branch isolation, and Postgres FTS index.
- Exact file/symbol + FTS retrieval returning bounded packages, `estimated_tokens`, commit basis, `verification_status`, and `freshness_status`. Every retrieval logged to `retrieval_events`.
- Checkpoint save/latest/recover keyed by `task_id` + `branch` + `repository_id`.
- Complete `/api/v1` REST surface (including parity endpoints for revoke, search, freshness, activity, warning ack).
- Thin MCP server adapter supporting **both Streamable HTTP and stdio** (12 core tools + key resources).
- Minimal Next.js dashboard: sign-in, repo connect/index status, context browser, agent/checkpoint activity.

### Phase 4: Sync, Invalidation & Impact

**Goal**: Deliver incremental commit and same-repo PR synchronization, NetworkX downstream dependency impact traversal, commit-relative freshness evaluation, per-actor/per-task impact warning acknowledgement across unlimited users and agents, and the parameterized N-user / M-agent MVP Gate E2E proof in CI.
**Depends on**: Phase 3
**Requirements**: [REQ-016, REQ-021, REQ-042, REQ-043, REQ-044, REQ-045, REQ-046, REQ-047, REQ-070, REQ-083, NFR-006]
**Success Criteria** (what must be TRUE):
  1. Pushing a commit or opening/updating a same-repo PR incrementally re-parses only added/modified TS/JS files (reusing parent AST entities for unchanged files), reconciles deletions/renames/merges/force-pushes, and records a `ChangeSet`.
  2. NetworkX reverse-dependency BFS (`max_depth=3`) classifies deleted/signature-changed symbols (`invalidated` direct, `needs_revalidation` up to 3 hops) vs body-only edits (`needs_revalidation` direct + 1 hop) vs untouched (`current`), without erasing `verification_status`.
  3. Concurrent developers (`N`) and agents (`M`) independently receive and acknowledge impact warnings via `/api/v1/impact/*`, MCP (`analyze_change_impact`, `acknowledge_impact_warning`, `check_context_freshness`), inline retrieval/checkpoint recovery warnings, and the Next.js repo detail view without one actor's acknowledgement hiding warnings from another.
  4. The parameterized `N`-user / `M`-agent MVP Gate E2E test passes deterministically in CI across commit push, stale warning propagation, independent acknowledgements, context refresh, checkpoint drift recovery, and token telemetry.

**Plans**: 3 plans

Plans:
**Wave 1**
- [ ] 04-01: Incremental SHA-256 AST reuse, full TS/JS declaration signatures, same-repo PR webhook sync, networkx pin & Alembic 0002 ImpactAcknowledgement migration

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 04-02: NetworkX 0-1 hop reverse-dependency impact engine, 5-state commit-relative FreshnessStatus, cross-commit stable_key resolution & per-actor acknowledgements

**Wave 3** *(blocked on Wave 2 completion)*
- [ ] 04-03: /api/v1/impact/* REST & thin-HTTP FastMCP parity, OpenAPI export, Next.js freshness/impact UI & parameterized N-user x M-agent MVP Gate E2E suite

- Incremental commit processing on push and same-repo `pull_request` (`opened`, `synchronize`, `reopened`) events using snapshot SHA-256 diff + parent AST reuse.
- Commit-relative freshness evaluator (`current | needs_revalidation | invalidated | historical | unknown`).
- NetworkX downstream dependency traversal from persisted `dependency_edges` (`max_depth=3`).
- Link impacted entities via `stable_key` to contexts, checkpoints, and active deduplicated `task_entity_links`; record `impact_results` and per-actor/per-task `impact_acknowledgements` (Alembic `0002`).
- Surface freshness badges and impact warnings + Acknowledge action on `frontend/src/app/repos/[id]/page.tsx`.
- **MVP Proof E2E Test in CI:** Parameterized `N` users / `M` MCP agents on a TS/JS repo run the full save → retrieve → interface-change push → incremental re-index → independent stale warnings & acks → update → checkpoint recovery → token estimate loop.

### Phase 5: Context Optimization & Evals

**Goal**: Add `pgvector` configurable embeddings, weighted ranking, deduplication, lossless structured compression, token budgets, delta retrieval, and benchmark evaluation suite.
**Depends on**: Phase 4
**Requirements**: [REQ-053, REQ-054, REQ-055, REQ-056, REQ-057, REQ-058, REQ-059, NFR-007]
**Success Criteria** (what must be TRUE):
  1. Hybrid FTS + `pgvector` retrieval with ranking, dedup, compression, and budgets demonstrates measurable token reduction against a defined baseline without task-quality regression.
**Plans**: 2 plans

Plans:
**Wave 1**
- [x] 05-01: Configurable embeddings, ContextEmbedding (Alembic 0003), hybrid FTS+vector ranking & state-preserving deduplication

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 05-02: Lossless compression, token budgets, delta retrieval, LRU cache, telemetry, OpenAPI & eval suite

### Phase 6: Visual Intelligence & Analytics

**Goal**: Deliver interactive Cytoscape.js bounded subgraph UI, conflict resolution workflow, context health & token analytics charts, and real-time subscriber notifications.
**Depends on**: Phase 5
**Requirements**: [REQ-025, REQ-026, REQ-027, REQ-036, REQ-048, REQ-071, REQ-072, REQ-073, REQ-074, REQ-085]
**Success Criteria** (what must be TRUE):
  1. Bounded subgraph UI renders up to a few thousand nodes interactively with accessible non-color status labels, Playwright E2E, and keyboard navigation passing.
**Plans**: 3 plans

Plans:
**Wave 1**
- [x] 06-01: Private/shared context scopes, structured decision rationale, conflict resolution workflow & checkpoint history

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 06-02: Bounded Cytoscape subgraph & token/health analytics APIs, AgentSubscription (Alembic 0004), SSE stream & HMAC webhooks

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 06-03: Cytoscape.js accessible SubgraphExplorer, Conflict Resolution & Token Analytics UI, Checkpoint History & SSE live refresh

### Phase 7: Hardening & Production v1

**Goal**: Deliver optional SCIP TypeScript indexing, full audit/retention/deletion workflows, security & prompt-injection review, load testing, backup/restore drills, and operator runbooks.
**Depends on**: Phase 6
**Requirements**: [REQ-006, REQ-007, REQ-018, NFR-010]
**Success Criteria** (what must be TRUE):
  1. All PRD §16 and TRD §23 technical completion gates pass under load and security audit.
**Plans**: 3 plans

Plans:
**Wave 1**
- [x] 07-01: Searchable/exportable audit log, retention policies, tombstoning & erasure (Alembic 0005)

**Wave 2** *(blocked on Wave 1)*
- [x] 07-02: Optional SCIP JSON edges, security headers/rate limit, prompt-injection regression tests

**Wave 3** *(blocked on Wave 2)*
- [x] 07-03: Playwright+axe E2E, audit UI, load test, runbooks & CI gate

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation & Contracts | 1/1 | Complete | 2026-12-30 |
| 2. GitHub & TS/JS Indexing | 1/1 | Complete | 2026-12-30 |
| 3. Shared Context, Checkpoints & MCP | 1/1 | Complete | 2026-12-30 |
| 4. Sync, Invalidation & Impact | 3/3 | Complete | 2026-12-30 |
| 5. Context Optimization & Evals | 2/2 | Complete | 2026-12-30 |
| 6. Visual Intelligence & Analytics | 3/3 | Complete | 2026-12-30 |
| 7. Hardening & Production v1 | 3/3 | Complete | 2027-01-02 |
| 8. Local Dev Experience & Self-Serve Onboarding | 1/1 | Complete | 2027-01-02 |
| 9. Zero-Friction UX & Automatic Agent Flow | 1/1 | Complete | 2027-01-02 |

## Explicitly Deferred (Post-v1 / YAGNI)

- Python/Go/Java/Rust analyzers (`REQ-019`)
- GitLab integration
- Hosted SaaS billing / multi-region infra
- Temporal, Kafka, Qdrant, dedicated graph DB, microservices
- Auto-merging or unapproved code edits
- Langfuse (defer until LLM summarization/compression ships)



