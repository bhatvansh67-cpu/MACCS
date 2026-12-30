# MACCS — Shared Context Intelligence (SCI)

Repository-centric, multi-tenant context intelligence layer for teams using multiple developers and AI coding agents.

## Status (Phases 1–3 Complete)
- **Phase 1 — Foundation & Contracts:** FastAPI modular monolith, async SQLAlchemy 2.x (`psycopg`), Alembic baseline (25 tables + Postgres FTS `tsvector`/`GIN`), GitHub OAuth + HTTP-only sessions, scoped `maccs_ak_` agent API keys, centralized app-layer AuthZ, Docker Compose, GitHub Actions CI.
- **Phase 2 — GitHub & TS/JS Indexing:** Verified HMAC webhooks (100% delivery dedupe), Postgres `SKIP LOCKED` worker queue with backoff/dead-letter, safe tarball/dir snapshot loader + regex secret scanner, Tree-sitter TS/TSX/JS/JSX parser w/ `tsconfig.json` `paths`/`baseUrl` and ESM `.js`→`.ts` import resolution.
- **Phase 3 — Shared Context, Checkpoints & MCP:** Context CRUD w/ write-time secret rejection (`422`), human-only verification, `supersedes_id` history, exact+FTS retrieval + `retrieval_events`, checkpoints keyed by `(repo, branch, task_id)` w/ `working_tree_dirty`, Streamable HTTP (`/mcp`) + `stdio` MCP adapter, minimal Next.js dashboard (`frontend/`).

## Collaborator / Agent Quickstart
1. Read `.planning/STATE.md`, `.planning/PROJECT.md`, `.planning/ROADMAP.md`, and `.planning/REQUIREMENTS.md` to sync full project context and locked decisions.
2. Backend checks:
   ```powershell
   cd backend
   uv sync --dev
   uv run ruff check .
   uv run mypy app
   uv run pytest -v
   ```
3. Frontend checks:
   ```powershell
   cd frontend
   npm install
   npm run typecheck
   npm run build
   ```
4. Local stack (requires Docker Desktop): copy `.env.example` → `.env`, then `docker compose -f infra/compose/docker-compose.yml up --build`.
5. **Next phase:** `/gsd-discuss-phase 4` (incremental sync, NetworkX downstream impact, `pull_request` events, stale warnings, and MVP Gate E2E test).

## Docs & Contracts
- [Shared_Context_Intelligence_PRD.md](./Shared_Context_Intelligence_PRD.md)
- [Shared_Context_Intelligence_TRD.md](./Shared_Context_Intelligence_TRD.md)
- [docs/architecture.md](./docs/architecture.md)
- [contracts/openapi/openapi.json](./contracts/openapi/openapi.json)
- [contracts/mcp/README.md](./contracts/mcp/README.md)
- [contracts/events/README.md](./contracts/events/README.md)
