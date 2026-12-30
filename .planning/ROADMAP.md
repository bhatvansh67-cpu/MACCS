# MACCS Roadmap

Maps TRD §20 (Phases 1–7) and PRD §14 (Releases R0–R4) cleanly, with the **MVP Gate at Phase 4**.

## Phase Summary

| Phase | PRD Release | Goal | Key Requirements | Gate / Milestone |
|---|---|---|---|---|
| **1. Foundation & Contracts** | R0 | Verify GA stack, scaffold monorepo, Docker Compose, DB schema, Auth & AuthZ | `REQ-001`, `REQ-003`, `REQ-004`, `REQ-005`, `REQ-006` (base), `NFR-001`, `NFR-003`, `NFR-008`, `NFR-009` | Fresh migrations + cross-tenant isolation tests pass |
| **2. GitHub & TS/JS Indexing** | R0 | GitHub App, webhook receiver, job worker, Tree-sitter TS/JS parser & import graph | `REQ-002`, `REQ-010`–`REQ-015`, `REQ-017`, `REQ-040`, `REQ-041`, `NFR-002`, `NFR-004`, `NFR-005` | Repo indexed at commit SHA; **100%** webhook replay idempotency |
| **3. Shared Context, Checkpoints & MCP** | R1 | Context CRUD/history, exact+FTS retrieval, checkpoints (`task_id`), REST `/api/v1`, MCP (HTTP+stdio), minimal UI | `REQ-020`–`REQ-024`, `REQ-030`–`REQ-035`, `REQ-050`–`REQ-052`, `REQ-070`, `REQ-080`–`REQ-084` | Agents A & B connect via MCP, share context, save & recover checkpoints |
| **4. Sync, Invalidation & Impact** | R2 | Incremental diffing (incl. merges/force-push), NetworkX traversal, freshness engine, warnings | `REQ-016`, `REQ-042`–`REQ-047`, `NFR-006` | **MVP GATE:** Full 2-dev / 2-agent E2E proof scenario passes in CI |
| **5. Context Optimization & Evals** | R3 | Add `pgvector` + configurable embeddings, ranking, dedup, compression, budgets, delta/cache, eval suite | `REQ-053`–`REQ-059`, `NFR-007` | Proven token reduction vs. defined baseline with no quality regression |
| **6. Visual Intelligence & Analytics** | R4 | Cytoscape.js bounded subgraph UI, conflict resolution, context health & token analytics | `REQ-025`–`REQ-027`, `REQ-036`, `REQ-071`–`REQ-074`, `REQ-048`, `REQ-085` | Graph usable at few-thousand nodes; Playwright E2E + a11y green |
| **7. Hardening & Production v1** | R4 | SCIP for TS, audit/retention/deletion, security & prompt-injection review, load tests, backups, runbooks | `REQ-006` (full), `REQ-007`, `REQ-018`, `NFR-010` | All PRD §16 / TRD §23 technical completion checks pass |

---

## Phase Details

### Phase 1 — Foundation & Contracts
- Pin verified GA compatibility matrix (Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Tree-sitter, MCP SDK, Next.js).
- Scaffold monorepo: `backend/`, `frontend/`, `contracts/{openapi,mcp,events}/`, `docs/`, `infra/`, `scripts/`.
- Minimal Docker Compose: `api`, `worker`, `postgres`, `frontend` + `.env.example`.
- Alembic baseline schema covering full MVP domain:
  - Identity/access: `organizations`, `users`, `organization_members`, `repository_installations`, `repositories`, `agents`, `agent_sessions`, `api_credentials` (hashed), `audit_events`.
  - Code graph: `branches`, `commits`, `code_entities`, `dependency_edges`, `change_sets`, `impact_results`, `task_entity_links`.
  - Knowledge & memory: `context_records` (separate `verification_status`), `context_conflicts`, `context_entity_links`, `checkpoints` (with `task_id` & `working_tree_dirty`), `checkpoint_entity_links`.
  - Ops & analytics: `webhook_deliveries` (unique `delivery_id`), `indexing_jobs`, `retrieval_events`.
- GitHub OAuth login flow + scoped agent API key issuance/rotation/revocation + centralized app-layer AuthZ.
- Health/readiness endpoints, OpenTelemetry base instrumentation, CI pipeline (lint, typecheck, pytest, migration check).

### Phase 2 — GitHub & TS/JS Indexing
- GitHub App installation, repo selection, and revocation handling.
- Raw webhook receiver (`/api/v1/webhooks/github`): HMAC verification, size limits, unique `delivery_id` persistence, fast `< 1s` ack.
- Postgres-backed job queue + worker loop with bounded exponential backoff & idempotency keys.
- Snapshot fetcher (safe tarball/shallow fetch, max size, symlink & binary guards, secret scanning/redaction filter).
- Tree-sitter analyzer for TypeScript / TSX / JavaScript / JSX: files, exports, classes, functions, methods, static imports/re-exports.
- Coverage & unresolved import tracking; branch `last_indexed_commit` watermark updated only on full stage completion.

### Phase 3 — Shared Context, Checkpoints & MCP
- Context record API & service with immutable versioning (`supersedes_id`), provenance, branch isolation, and Postgres FTS index.
- Exact file/symbol + FTS retrieval returning bounded packages, `estimated_tokens`, commit basis, `verification_status`, and `freshness_status`. Every retrieval logged to `retrieval_events`.
- Checkpoint save/latest/recover keyed by `task_id` + `branch` + `repository_id`.
- Complete `/api/v1` REST surface (including parity endpoints for revoke, search, freshness, activity, warning ack).
- Thin MCP server adapter supporting **both Streamable HTTP and stdio** (12 core tools + key resources).
- Minimal Next.js dashboard: sign-in, repo connect/index status, context browser, agent/checkpoint activity.

### Phase 4 — Sync, Invalidation & Impact *(MVP Gate)*
- Incremental commit processing on push/PR events (add/modify/delete/rename, merge commits, force-push reconciliation).
- Commit-relative freshness evaluator (`current | needs_revalidation | invalidated | historical | unknown`).
- NetworkX downstream dependency traversal from persisted `dependency_edges`.
- Link impacted entities to contexts, checkpoints, and active `task_entity_links`; record `impact_results` and emit pullable warnings (+ warning acknowledgement).
- **MVP Proof E2E Test in CI:** Two users / two MCP agents on a sample TS/JS repo run the full save → retrieve → interface-change push → re-index → stale warning → update → checkpoint recovery → token estimate loop.

### Phase 5 — Context Optimization & Evals
- Decide embedding provider/model/dim; add `pgvector` extension, migration, and hybrid FTS + vector retrieval.
- Weighted ranking model with hard tenant/permission/freshness gates.
- Deduplication, lossless structured compression (non-LLM first; optional LLM behind feature flag), token budgets with overflow warnings, deterministic package versioning & delta retrieval.
- Evaluate on curated TS/JS benchmark repos against a fair reproducible baseline (measure precision/recall, token savings, latency, critical-omission rate, task pass rate). Add Valkey only if cache/coord benchmarks justify it.

### Phase 6 — Visual Intelligence & Analytics
- Interactive Cytoscape.js bounded subgraph UI (search, filter, neighborhood expand, changed/affected/stale/conflict/inferred states with non-color labels/icons).
- Conflict inspection & human verify/dispute UI; private vs. shared context scopes; checkpoint history.
- Token usage, cache hit, retrieval latency, and coverage analytics dashboard.
- Optional real-time subscriber alerts (SSE/WebSocket) & agent webhook subscriptions.
- Playwright E2E + keyboard accessibility checks.

### Phase 7 — Hardening & Production v1
- Optional SCIP TypeScript indexer for richer definitions/references.
- Full audit log query/export + retention & deletion/tombstoning workflows.
- Security audit (tenant isolation fuzzing, prompt-injection tests, secret leakage checks, dependency scan).
- Load testing against NFR latency targets, backup/restore drill, OTel alerting, deployment & operator runbooks.

## Explicitly Deferred (Post-v1 / YAGNI)
- Python/Go/Java/Rust analyzers (`REQ-019`)
- GitLab integration
- Hosted SaaS billing / multi-region infra
- Temporal, Kafka, Qdrant, dedicated graph DB, microservices
- Auto-merging or unapproved code edits
- Langfuse (defer until LLM summarization/compression ships)
