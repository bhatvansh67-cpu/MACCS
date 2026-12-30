# Event Contracts

## GitHub Webhook Intake (`POST /api/v1/webhooks/github`)
- Secured by `X-Hub-Signature-256` HMAC-SHA256 verified over raw bytes.
- Max raw payload size: `GITHUB_WEBHOOK_MAX_BYTES` (default 5 MB).
- Deduplicated by unique `(provider, delivery_id)` in `webhook_deliveries`. Replays return `200 OK` with `status: "duplicate"`.
- Supported events (Phase 2): `push`, `installation`, `installation_repositories`. (`pull_request` added in Phase 4.)

## Indexing Job (`indexing_jobs`)
- Unique `idempotency_key` defaults to `{repository_id}:{branch_name}:{commit_sha}:{job_type}` (or caller's `Idempotency-Key` header on manual trigger).
- Status lifecycle: `pending` → `running` → `succeeded` | `pending` (backoff `min(300, 5 * 2^(attempts-1))`) | `dead_letter`.
- Claimed via `FOR UPDATE SKIP LOCKED` on PostgreSQL.
