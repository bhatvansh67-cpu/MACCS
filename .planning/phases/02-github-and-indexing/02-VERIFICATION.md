# Phase 2 Verification — GitHub & TS/JS Indexing

**Date:** 2026-12-30
**Status:** Verified (all local lint/format/type/test/OpenAPI checks green)

## New Locked Dependencies (`backend/uv.lock`)

- `tree-sitter==0.27.0`
- `tree-sitter-typescript==0.23.2`
- `tree-sitter-javascript==0.25.0`
- `pyjwt==2.15.1` + `cryptography==51.0.1`

## Checks Executed

| Check | Result |
|---|---|
| `ruff check .` | **PASS** — `All checks passed!` |
| `ruff format --check .` | **PASS** — `59 files already formatted` |
| `mypy app` (strict) | **PASS** — `Success: no issues found in 50 source files` |
| `pytest backend/tests -v` | **PASS** — `21 passed in 5.84s` (0 warnings) |
| `python -m app.scripts.export_openapi` | **PASS** — regenerated `contracts/openapi/openapi.json` |

## Bugs Caught & Fixed During Verification

1. `backend/app/domain/indexing/queue.py`: `mark_job_failed` / `mark_job_succeeded` previously read expired ORM attributes after `db.rollback()` (causing `MissingGreenlet` in async SQLAlchemy). Fixed by passing `job_id: UUID` and re-querying inside the handler.
2. `backend/app/api/v1/webhooks.py`: updated deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` → `HTTP_413_CONTENT_TOO_LARGE`.

## Not Executed Locally (Known Host Gap)

- Live GitHub App webhook delivery / tarball download against GitHub API (needs registered GitHub App + HTTPS tunnel locally).
- PostgreSQL `FOR UPDATE SKIP LOCKED` concurrency test (Docker Desktop not installed on host; CI runs `postgres:17-alpine`).

## Minor Shortcuts Noted

- `backend/app/intelligence/tsconfig.py`: regex JSONC comment/trailing-comma stripping; ignores `tsconfig.json` `extends` chains until needed.
