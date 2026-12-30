# Phase 1 Context — Foundation & Contracts

**Phase:** 1 of 7 (PRD Release R0)
**Date:** 2026-12-30
**Status:** Discussed & locked — ready for `/gsd-plan-phase 1`

## Phase Goal

Deliver a reproducible, tested modular-monolith backend foundation with verified GA dependencies, Docker Compose local runtime, complete initial PostgreSQL schema + Alembic migrations, GitHub OAuth user auth + scoped agent API keys, centralized tenant/repo AuthZ, base OpenTelemetry hooks, and GitHub Actions CI.

## Locked Decisions (Inherited from Stage 0 — `PROJECT.md`)

- **Product / Engine:** MACCS / SCI
- **Deployment:** Self-hosted first (Docker Compose, multi-tenant schema preserved)
- **Git Provider:** GitHub-only MVP
- **Stack Policy:** Latest compatible GA versions verified and pinned in lockfiles
- **AuthZ Model:** Centralized app-layer AuthZ (no Postgres RLS in MVP)
- **Status Model Split:** `verification_status` (`verified | proposed | unverified | historical | conflicted`) separate from commit-relative `freshness_status` (`current | needs_revalidation | invalidated | historical | unknown`)
- **MVP Retrieval Basis:** Exact file/symbol + Postgres FTS (`pgvector` deferred to Phase 5)
- **Deferred Infrastructure:** Valkey, Langfuse, Temporal, Qdrant, dedicated graph DB, microservices

## Locked Phase 1 Implementation Decisions

| Area | Decision | Rationale / Detail |
|---|---|---|
| **Python Tooling** | **Install `uv`**; pin Python `3.13` + `uv.lock` | Matches TRD §1.1. Note: `uv` is not currently on PATH on this machine (host has Python `3.13.5`). |
| **Local Runtime** | **Full Docker Compose** (`postgres`, `api`, `worker`) with optional local hot-reload | Reproducible parity across devs & CI. Note: `docker` is not currently on PATH on this machine — Phase 1 must flag installing/starting Docker Desktop as a host prerequisite. |
| **Monorepo Scope in Phase 1** | **`backend/` + `contracts/` + `infra/` + `docs/` + `scripts/`** | **Defer `frontend/` Next.js scaffold to Phase 3** to keep Phase 1 lean and focused on foundation & contracts. |
| **ORM & DB Conventions** | **Async SQLAlchemy 2.x (`psycopg` 3 async)** + **UUIDv4 PKs** + **explicit `organization_id` on every tenant-owned table** | Clean async FastAPI integration, native Windows/Linux wheel support via `psycopg[binary]`, simple uniform PK generation, and single-column tenant scoping for centralized AuthZ and indexes. |
| **Timestamp & History Conventions** | UTC `timestamptz` (`created_at`, `updated_at`), immutable history fields (`supersedes_id`, `invalidated_by_commit`), nullable `deleted_at` / tombstone marker for retention/erasure workflows | Supports both `REQ-024` (preserve history) and `REQ-007` (retention/deletion). |
| **User Sessions** | **GitHub OAuth → signed HTTP-only cookie** (`SameSite=Lax`, `Secure` outside local HTTP) | Safe default for web dashboard (Phase 3+); avoids exposing tokens to JS. DB-backed session table allows instant revocation. |
| **Agent API Keys** | **`maccs_ak_<prefix>_<secret>` format; store SHA-256 hash + key prefix only** | Never store plaintext keys; support lookup by prefix, scoping to `org`/`repo`/capabilities, expiration, rotation, and instant revocation (`REQ-005`, `REQ-082`). |
| **Dev Seed Mode** | **Explicit opt-in dev-only seed CLI/flag** (`MACCS_DEV_SEED=true`, refused when `ENV=production`) | Lets developers & CI exercise APIs and tests before registering a GitHub OAuth App; zero prod bypass risk. |
| **CI / Quality Gates** | **GitHub Actions CI:** `ruff` (lint + format check) + `mypy` + `pytest` against **real PostgreSQL service container** + fresh `alembic upgrade head` & `downgrade base` round-trip check | Guarantees migrations, Postgres SQL/FTS, and tenant-isolation tests stay green from day one. |

## Initial Database Schema Scope (Alembic Baseline)

Organize migrations cleanly into one baseline revision covering:
1. **Identity & Access:** `organizations`, `users`, `organization_members`, `user_sessions`, `repository_installations`, `repositories`, `agents`, `agent_sessions`, `api_credentials` (hashed `maccs_ak_` keys), `audit_events`.
2. **Code Graph (schema-only in Phase 1, populated Phase 2):** `branches`, `commits`, `code_entities`, `dependency_edges`, `change_sets`, `impact_results`, `task_entity_links`.
3. **Context & Memory (schema-only in Phase 1, populated Phase 3):** `context_records` (with `verification_status` enum + Postgres `tsvector` generated column/GIN index for FTS), `context_conflicts`, `context_entity_links`, `checkpoints` (with `task_id` and `working_tree_dirty`), `checkpoint_entity_links`.
4. **Ops & Analytics:** `webhook_deliveries` (unique `delivery_id`), `indexing_jobs` (idempotency key, retry/backoff state), `retrieval_events`.

*All tenant-owned tables carry a non-null `organization_id` FK with supporting composite indexes.*

## Baseline Endpoints & Modules in Phase 1

- **System:** `GET /healthz` (liveness), `GET /readyz` (DB connectivity)
- **Auth & Orgs:** GitHub OAuth start/callback/logout (`/api/v1/auth/github`, `/callback`, `/logout`), `GET /api/v1/auth/me`, org CRUD/membership basics (`/api/v1/organizations`)
- **Repos & Agents (CRUD/revoke metadata only; indexing in Phase 2):** `POST/GET/DELETE /api/v1/repositories`, `POST/GET/DELETE /api/v1/agents`, API key create/rotate/revoke
- **Core AuthZ:** Centralized dependency/service enforcing org membership, repo access, and agent key scopes (zero ad-hoc endpoint checks)
- **Worker entry point:** `python -m app.workers.main` stub verifying DB connection and graceful shutdown (job handlers added Phase 2)
- **Contracts:** Exported `contracts/openapi/openapi.json` snapshot check

## Environment Constraints Detected (30 Dec 2026)

- **Host OS:** Windows (PowerShell 5.1)
- **Installed:** `Python 3.13.5`, `Node v22.17.1`
- **Missing from PATH:** `uv`, `docker`
- **Planning impact:** Plan a **Task 0 pre-flight step** (check/install `uv` and Docker Desktop on dev host; verify live GA versions of FastAPI, Pydantic, SQLAlchemy, psycopg, Alembic, PostgreSQL, Tree-sitter, and MCP SDK before writing `pyproject.toml`/`uv.lock`).

## Explicitly Out of Scope for Phase 1 (Redirected)

- `frontend/` Next.js scaffold → **Phase 3**
- GitHub App webhook handler & Tree-sitter TS/JS indexing → **Phase 2**
- Context CRUD, FTS retrieval logic, checkpoints & MCP server → **Phase 3**
- Incremental sync, NetworkX impact traversal & freshness evaluation → **Phase 4**
- `pgvector`, embeddings, Valkey, Langfuse → **Phase 5+**
- Postgres RLS → **Deferred** (centralized app-layer AuthZ + automated isolation tests for MVP)

## Verification Criteria for Phase 1 Complete

1. `uv.lock` pinned with verified compatible GA releases (no floating versions).
2. `docker compose up --build` starts `postgres`, `api`, and `worker`; `/healthz` and `/readyz` return `200`.
3. `alembic upgrade head`, `alembic downgrade base`, and `alembic upgrade head` succeed cleanly on a fresh PostgreSQL DB.
4. Automated `pytest` suite covers: health/readiness, GitHub OAuth flow (mocked), `maccs_ak_` key hashing/scoping/revocation, dev-seed refusal in `ENV=production`, and **cross-tenant isolation** across orgs/repos/agents.
5. `ruff`, `mypy`, and OpenAPI contract export pass in GitHub Actions CI.
