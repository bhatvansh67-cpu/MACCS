# Operations Runbook

## Boot
`docker compose -f infra/compose/docker-compose.yml up` (API, worker, Postgres, frontend). Copy `.env.example`; set `SESSION_SECRET` (>=32 random chars), `COOKIE_SECURE=true`, `ENV=production`, GitHub App + webhook secrets via your secrets manager. Production refuses dev seed and default secrets (see `app/core/config.py`).

## Migrations
`uv run alembic upgrade head` before starting new API/worker versions. Every revision (0001-0005) is reversible: `alembic downgrade -1`.

## Backup / restore drill (run quarterly)
1. Backup: `pg_dump -Fc -h $PGHOST -U $PGUSER maccs > maccs-$(date +%F).dump`.
2. Restore into a scratch DB: `createdb maccs_restore && pg_restore -d maccs_restore --no-owner maccs-*.dump`.
3. Verify: `DATABASE_URL=...maccs_restore alembic current` shows `0005_retention_policies`; `SELECT count(*) FROM context_records;` matches source.
4. Point a staging API at the restore and call `/readyz`, then `GET /api/v1/repositories`.
5. Record RTO/RPO in the drill log. Target: RPO <= 24h (daily dump), RTO <= 1h.

## Key rotation
- Agent keys: `POST /api/v1/agents/{id}/keys/{key_id}/rotate` (old key stops immediately); revoke with `DELETE`.
- `SESSION_SECRET`: rotating invalidates all user sessions (acceptable; users re-login).
- GitHub webhook secret: update in GitHub App and `GITHUB_WEBHOOK_SECRET` together; deliveries in between are rejected (401) and GitHub retries.

## Retention & erasure
- `PUT /api/v1/retention/policy` (org admin): `context_retention_days`, `audit_retention_days` (>=30).
- The worker sweeps daily; `POST /api/v1/retention/run` forces it. Contexts are tombstoned (ids, supersede chain and verification history kept, content cleared).
- Full erasure of a repo's derived data: `DELETE /api/v1/retention/repositories/{id}/data` (org owner). Audited.

## Audit
`GET /api/v1/audit` and `/audit/export?fmt=csv|ndjson` (org admin). UI: `/audit`.

## Incident response
1. Suspected key leak: rotate/revoke the key, export audit filtered by `actor_type=agent`.
2. Suspected cross-tenant bug: disable the affected route at the proxy, run `pytest tests/test_tenant_isolation_and_keys.py`.
3. Index poisoning / injection report: tombstone via retention run or erase repo data; all retrieval output is marked `untrusted_data`.
4. Webhook flood: size cap (5 MB) + HMAC reject before parsing; write endpoints rate-limited (`RATE_LIMIT_PER_MINUTE`).

## Known limits
Rate limiting and the SSE hub are per-process; use a shared store (Redis / Postgres LISTEN/NOTIFY) before running multiple API replicas.
