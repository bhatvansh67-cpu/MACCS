# MACCS Architecture (Phase 1 Baseline)

MACCS is a modular monolith powered by the **Shared Context Intelligence (SCI)** engine.

## Runtime Components
- **API (`backend/app/main.py`):** FastAPI service exposing `/healthz`, `/readyz`, and `/api/v1/*`.
- **Worker (`backend/app/workers/main.py`):** Separate process command from the same codebase (stub in Phase 1; polls `indexing_jobs` in Phase 2).
- **Database:** PostgreSQL with baseline Alembic migration `0001_initial_schema` covering identity/access, code graph, context/checkpoints (including `tsvector` + GIN FTS index on `context_records`), and ops/analytics.

## Key Security Boundaries
1. **Centralized AuthZ (`backend/app/core/permissions.py`):** Every endpoint checks `ActorContext` (org membership, admin role, agent repo allowlist, and capability scopes). Foreign-tenant entity lookups return `404` to prevent UUID enumeration.
2. **User Auth:** GitHub OAuth with signed short-lived CSRF `state` token → DB-backed session (`user_sessions`, SHA-256 hashed) stored in an HTTP-only cookie (`SameSite=Lax`). GitHub OAuth access tokens are never persisted.
3. **Agent Auth:** `maccs_ak_<prefix>_<secret>` API keys stored as SHA-256 hash + lookup prefix only. Keys support repo allowlists, scopes, expiration, rotation (atomic revoke + reissue), and instant revocation.
4. **Dev Seed Guard:** `app/scripts/seed_dev.py` requires `MACCS_DEV_SEED=true` and `Settings` refuses startup if `MACCS_DEV_SEED=true` while `ENV=production`.
5. **Status Model Split:** `verification_status` (intrinsic truth) is stored separately from commit-relative `freshness_status` (evaluated in Phase 4).
