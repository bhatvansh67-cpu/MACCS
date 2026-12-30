# Phase 2 Context — GitHub & TS/JS Indexing

**Phase:** 2 of 7 (PRD Release R0)
**Date:** 2026-12-30
**Status:** Discussed & locked — ready for `/gsd-plan-phase 2`

## Phase Goal

Deliver verified GitHub App webhook intake (100% deterministic replay idempotency), a PostgreSQL-backed durable job worker (`FOR UPDATE SKIP LOCKED`), safe tarball/local-dir snapshot fetching with secret scanning, first-class Tree-sitter parsing for TypeScript/JavaScript (`ts`, `tsx`, `js`, `jsx`, `mjs`, `cjs`), static import/re-export dependency graph extraction (including `tsconfig.json` `paths`/`baseUrl`), and coverage/unresolved-import reporting.

## Locked Phase 2 Implementation Decisions

| Area | Decision | Detail |
|---|---|---|
| **Snapshot Fetching** | **GitHub tarball API + local-directory adapter** | No `git` binary required. Strict archive extraction guards against path traversal (`..`), symlinks/hardlinks, and zip/tar bombs. Local-dir adapter enables fast deterministic tests & self-hosted debugging. |
| **Webhook Events & Triggers** | **`push`, `installation`, `installation_repositories` + manual `POST /api/v1/repositories/{id}/index`** | Defer `pull_request` events to Phase 4. Manual endpoint supports `Idempotency-Key` header and lets teams trigger/retry indexing before registering a GitHub App webhook tunnel. |
| **Webhook Security & Idempotency** | **HMAC `X-Hub-Signature-256` (`hmac.compare_digest`), raw payload size limit (default 5 MB), unique `(provider, delivery_id)` row in `webhook_deliveries`** | Verify signature over **raw request bytes** before parsing JSON. Duplicate delivery IDs return `200 OK` without enqueueing duplicate jobs (**100%** deterministic replay pass rate). |
| **GitHub App Auth** | **App ID + RSA private key (env/file path) → short-lived JWT → installation access token** | Tokens stay strictly in memory for the job duration — never logged, persisted, or passed to shared context. |
| **TS/JS Parsing** | **Tree-sitter (`tree-sitter` + `tree-sitter-typescript` + `tree-sitter-javascript`)** | Extract `file`, `class`, `interface`, `type_alias`, `function`, `method`, and `export` entities with deterministic `stable_key`, line/col spans, and concise signatures. |
| **Import Resolution** | **Relative paths, directory `index.*`, TS/JS extension mapping (incl. ESM `.js`→`.ts` / `.jsx`→`.tsx`), and basic `tsconfig.json` `paths`/`baseUrl` aliases** | External package imports recorded as unresolved/external metadata in coverage (never fabricated as internal file edges). Edges carry `edge_type` (`imports` / `reexports` / `defines`), `evidence_source="tree_sitter"`, and `confidence=1.0`. |
| **Exclusions & Secret Scanning** | **Built-in ignore globs + regex secret scanner (zero external binaries)** | Exclude `.git`, `node_modules`, `dist`, `build`, `.next`, `coverage`, `*.min.js`, binary files, `.env*`, `*.pem`, `*.key`, and files matching high-confidence secret patterns (AWS/GitHub/OpenAI/private-key headers). Skipped files & reasons are recorded in `index_coverage`. |
| **Safety Limits** | **50 MB max archive, 1 MB max file, 5,000 max files** (configurable via settings) | Enforce during streaming download, archive extraction, and directory walk; fail cleanly with explicit `error_category` if exceeded. |
| **Job Queue & Worker** | **Postgres `indexing_jobs` with `FOR UPDATE SKIP LOCKED`, `max_attempts=5`, capped exponential backoff (base 5s, cap 300s)** | Unique `idempotency_key` (`repo_id:branch:commit:job_type`). Transient errors retry with backoff; permanent errors (auth/validation/limit exceeded) go straight to `dead_letter`. Branch/repo `last_indexed_commit` watermark advances **only after** all entities, edges, and coverage commit transactionally. |

## API & Contract Additions in Phase 2

- `POST /api/v1/webhooks/github` — unauthenticated externally, secured by `X-Hub-Signature-256`; persists `webhook_deliveries`, enqueues `indexing_jobs` on `push`, updates/revokes `repository_installations` on `installation*`.
- `POST /api/v1/repositories/{id}/index` — admin or scoped agent (`repo:index`), accepts optional `branch` / `commit_sha` + `Idempotency-Key`, enqueues job and returns `202 Accepted` with job summary.
- `GET /api/v1/repositories/{id}/branches` — lists branches with `latest_commit_sha`, `last_indexed_commit_sha`, and `sync_status`.
- `GET /api/v1/repositories/{id}/jobs` — lists recent indexing jobs and failure categories.
- `contracts/events/README.md` updated with webhook/job payload schemas + `contracts/openapi/openapi.json` regenerated.

## New Dependencies (Pinned via `uv.lock`)

- `tree-sitter`
- `tree-sitter-typescript`
- `tree-sitter-javascript`
- `PyJWT[crypto]` *(for GitHub App RS256 installation JWTs)*

*(No `gitleaks`, `git`, `redis`, `celery`, or `SCIP` binary required in Phase 2.)*

## Explicitly Out of Scope for Phase 2 (Redirected)

- Context records CRUD, FTS retrieval, checkpoints, MCP server, minimal dashboard → **Phase 3**
- Incremental commit diffing, `pull_request` events, NetworkX downstream impact traversal, freshness evaluation, stale warnings → **Phase 4**
- `pgvector` embeddings & optimization → **Phase 5**
- SCIP TypeScript indexers → **Phase 7**

## Verification Criteria for Phase 2 Complete

1. Webhook HMAC check accepts valid signatures and rejects missing/tampered signatures & oversized payloads (`401`/`413`).
2. Replaying the same `X-GitHub-Delivery` ID returns `200` and produces **exactly 1** `webhook_deliveries` row and **1** `indexing_jobs` row (**100%** deterministic idempotency).
3. Safe tarball extractor rejects path traversal (`../evil`), symlinks, oversized archives, and excess file counts.
4. Secret scanner skips `.env` / private keys / hardcoded tokens and records skip reason in `index_coverage`.
5. Tree-sitter parser indexes a curated TS/TSX/JS/JSX fixture repo including `tsconfig.json` `paths` alias and ESM `.js`→`.ts` import, producing deterministic `code_entities`, `dependency_edges` (`imports`/`reexports`/`defines`), and accurate coverage/unresolved counts.
6. Worker claims jobs idempotently, retries transient errors with backoff, dead-letters permanent errors, and advances `last_indexed_commit` only on full transactional success.
7. Re-running indexing on the same `(repo, branch, commit)` is idempotent (no duplicate entities or edges).
8. `ruff`, `mypy`, `pytest`, and OpenAPI contract export all pass.
