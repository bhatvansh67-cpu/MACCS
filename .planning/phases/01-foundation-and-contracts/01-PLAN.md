# Phase 1 Plan — Foundation & Contracts

**Phase:** 1 of 7 (PRD Release R0)
**Context:** [01-CONTEXT.md](./01-CONTEXT.md)
**Strategy:** Wave-based modular-monolith foundation — zero premature features (`frontend/` deferred to Phase 3; indexing to Phase 2; MCP to Phase 3; `pgvector`/embeddings to Phase 5).

## Wave Breakdown

### Wave 1 — Tooling, Config & Database Schema
- `.gitignore`, `.env.example`, `backend/pyproject.toml` (Python 3.13+, `uv`-ready, `ruff`/`mypy`/`pytest` config)
- `backend/app/core/{config,logging,telemetry,database,security,permissions}.py`
- `backend/app/models/{base,enums,identity,graph,context,ops,__init__}.py` (all MVP tables, UUIDv4 PKs, `organization_id` on every tenant table, `verification_status` separate from `freshness_status`, `context_records` Postgres FTS `tsvector` generated column + GIN index, `checkpoints.task_id` + `working_tree_dirty`, `webhook_deliveries` unique `delivery_id`)
- `backend/alembic.ini`, `backend/migrations/{env.py,script.py.mako,versions/0001_initial_schema.py}`

### Wave 2 — API, Auth, Worker & Scripts
- `backend/app/schemas/{common,auth,organizations,repositories,agents}.py`
- `backend/app/api/deps.py` (cookie OR `maccs_ak_` bearer auth + centralized AuthZ helpers)
- `backend/app/api/v1/{router,auth,organizations,repositories,agents}.py`
- `backend/app/main.py` (`/healthz`, `/readyz`, `/api/v1`, request-ID middleware, structured error handlers)
- `backend/app/workers/main.py` (DB readiness + graceful shutdown loop stub)
- `backend/app/scripts/{seed_dev,export_openapi}.py`

### Wave 3 — Infra, CI, Contracts & Tests
- `infra/docker/Dockerfile.backend`, `infra/compose/docker-compose.yml`
- `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest` on real Postgres service, `alembic upgrade/downgrade/upgrade`, OpenAPI drift check)
- `contracts/openapi/openapi.json` (generated), `contracts/mcp/README.md`, `contracts/events/README.md`, `docs/architecture.md`
- `backend/tests/` (health, config prod-seed refusal, security/key hashing/rotation/revocation, mocked GitHub OAuth + cookie session/logout, dev-seed guard, **cross-tenant isolation**, migration metadata check)

### Wave 4 — Verify & Close Phase
- Check/install `uv` and Python deps, generate `uv.lock` if network available
- Run `ruff check`, `ruff format --check`, `mypy`, `pytest`, OpenAPI export
- Document Docker/live-Postgres status honestly (Docker Desktop missing on host → flag as local host action; CI runs real Postgres)
- Write `.planning/phases/01-foundation-and-contracts/01-VERIFICATION.md` and update `STATE.md`
