# Phase 2 Plan — GitHub & TS/JS Indexing

**Phase:** 2 of 7 (PRD Release R0)
**Context:** [02-CONTEXT.md](./02-CONTEXT.md)

## Wave Breakdown

### Wave 1 — Dependencies & Config
- Update `backend/pyproject.toml` with `tree-sitter`, `tree-sitter-typescript`, `tree-sitter-javascript`, `PyJWT[crypto]` and lock via `uv sync --dev`
- Extend `backend/app/core/config.py` and `.env.example` with GitHub App, webhook, and snapshot limit settings

### Wave 2 — Integrations & Repository Intelligence
- `backend/app/integrations/github/{__init__,webhook,client}.py` (HMAC-SHA256 raw verification, App RS256 JWT + installation token exchange + capped tarball download)
- `backend/app/intelligence/{__init__,snapshot,tsconfig}.py` (safe tar extraction, local-dir adapter, ignore globs, regex secret scanner, JSONC `tsconfig.json` `paths`/`baseUrl`)
- `backend/app/intelligence/parsers/{__init__,ts_js}.py` (Tree-sitter TS/TSX/JS/JSX parser, deterministic `stable_key`, import/re-export/define graph, ESM `.js`→`.ts` resolution, coverage metrics)

### Wave 3 — Indexing Domain, Queue, Worker & API
- `backend/app/domain/indexing/{__init__,queue,service}.py` (idempotent enqueue, `FOR UPDATE SKIP LOCKED` claim, retry/backoff/dead-letter, transactional entity/edge persistence & watermark update)
- `backend/app/workers/main.py` (real polling loop executing GitHub tarball indexing jobs)
- `backend/app/schemas/indexing.py`, `backend/app/api/v1/webhooks.py`, additions to `backend/app/api/v1/repositories.py`, mount in `router.py`
- Update `contracts/events/README.md` & regenerate `contracts/openapi/openapi.json`

### Wave 4 — Fixture Repo, Tests & Verification
- Curated TS/TSX/JS/JSX fixture repo in `backend/tests/fixtures/sample_ts_repo/`
- `test_snapshot_and_secrets.py`, `test_ts_js_parser.py`, `test_webhooks_and_jobs.py`
- Run `ruff check`, `ruff format --check`, `mypy app`, `pytest`, OpenAPI export
- Write `02-VERIFICATION.md` and update `STATE.md`
