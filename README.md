# MACCS — Shared Context Intelligence (SCI)

Repository-centric, multi-tenant context intelligence layer for teams using multiple developers and AI coding agents.

## Status (Phases 1–6 Complete; Phase 7 WIP on `wip/phase-7-hardening`)
- **Phase 1 — Foundation & Contracts:** FastAPI modular monolith, async SQLAlchemy 2.x (`psycopg`), Alembic baseline (25 tables + Postgres FTS `tsvector`/`GIN`), GitHub OAuth + HTTP-only sessions, scoped `maccs_ak_` agent API keys, centralized app-layer AuthZ, Docker Compose, GitHub Actions CI.
- **Phase 2 — GitHub & TS/JS Indexing:** Verified HMAC webhooks (100% delivery dedupe), Postgres `SKIP LOCKED` worker queue with backoff/dead-letter, safe tarball/dir snapshot loader + regex secret scanner, Tree-sitter TS/TSX/JS/JSX parser w/ `tsconfig.json` `paths`/`baseUrl` and ESM `.js`→`.ts` import resolution.
- **Phase 3 — Shared Context, Checkpoints & MCP:** Context CRUD w/ write-time secret rejection (`422`), human-only verification, `supersedes_id` history, exact+FTS retrieval + `retrieval_events`, checkpoints keyed by `(repo, branch, task_id)` w/ `working_tree_dirty`, Streamable HTTP (`/mcp`) + `stdio` MCP adapter, minimal Next.js dashboard (`frontend/`).
- **Phase 4 — Sync, Invalidation & Impact (MVP Gate):** Incremental SHA-256 AST reuse, same-repo `pull_request` webhook sync (`ignored_fork_pr` guard), NetworkX reverse-dependency impact traversal (`max_depth=3`), 5-state commit-relative `FreshnessStatus`, per-actor/per-task `ImpactAcknowledgement` (Alembic `0002`), `/api/v1/impact/*` REST & FastMCP parity, Next.js freshness/impact UI, and parameterized N-user × M-agent MVP Gate E2E tests.
- **Phase 5 — Context Optimization & Evals:** Configurable embeddings (`none` | `local_hash` | `openai_compat`) + `ContextEmbedding` (Alembic `0003`), weighted hybrid ranking, state-preserving deduplication, lossless compression, critical-first token budgets, delta retrieval, bounded LRU+TTL cache, and retrieval eval suite.
- **Phase 6 — Visual Intelligence & Analytics:** Private/shared context scopes, structured `decision_rationale` & `rejected_alternatives`, human-only conflict workflow (`context_conflicts`), checkpoint supersession history, write-time cache eviction, bounded Cytoscape.js subgraph (`/subgraph`, `max_nodes <= 500`) & analytics (`/analytics`) endpoints, `AgentSubscription` (Alembic `0004`), SSE stream (`/subscriptions/stream`) + HMAC-signed webhooks, accessible `SubgraphExplorer`, Conflict Resolution UI, and live SSE refresh.
- **Phase 7 — Hardening & Production v1 (WIP):** Audit search/export (`GET /api/v1/audit`, `/audit/export`), `RetentionPolicy` + tombstoning/erasure (Alembic `0005`), optional SCIP JSON ingestion (`POST /api/v1/repositories/{id}/scip`), security headers/body-size cap/rate-limit middleware, prompt-injection regression tests, load test (`scripts/load_test.py` — 3,000 entities: `standard_p95=0.021s`, `cached_p95=0.012s`, `subgraph_max=0.154s`), audit UI (`/audit`), runbooks, and Playwright + axe-core E2E (1 strict-mode locator fix remaining — see `.planning/phases/07-hardening-and-production-v1/07-HANDOFF.md`).

## Collaborator / Agent Quickstart
1. Read `.planning/STATE.md`, `.planning/PROJECT.md`, `.planning/ROADMAP.md`, and `.planning/REQUIREMENTS.md` to sync full project context and locked decisions.
2. Backend checks:
   ```powershell
   cd backend
   uv sync --dev
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy app
   uv run pytest -v
   ```
3. Frontend checks:
   ```powershell
   cd frontend
   npm install
   npm run typecheck
   npm run build
   npm run e2e
   ```
4. Load test (synthetic 3,000-entity repo):
   ```powershell
   uv --directory backend run python ../scripts/load_test.py --entities 3000
   ```
5. Local stack (requires Docker Desktop): copy `.env.example` → `.env`, then `docker compose -f infra/compose/docker-compose.yml up --build`.
6. **Current handoff:** [07-HANDOFF.md](./.planning/phases/07-hardening-and-production-v1/07-HANDOFF.md) (finish Playwright E2E locator fix, CI E2E job, Phase 7 summaries & roadmap closeout).

## Docs & Contracts
- [Shared_Context_Intelligence_PRD.md](./Shared_Context_Intelligence_PRD.md)
- [Shared_Context_Intelligence_TRD.md](./Shared_Context_Intelligence_TRD.md)
- [docs/architecture.md](./docs/architecture.md)
- [docs/runbooks/operations.md](./docs/runbooks/operations.md)
- [docs/runbooks/security-review.md](./docs/runbooks/security-review.md)
- [contracts/openapi/openapi.json](./contracts/openapi/openapi.json)
- [contracts/mcp/README.md](./contracts/mcp/README.md)
- [contracts/events/README.md](./contracts/events/README.md)
