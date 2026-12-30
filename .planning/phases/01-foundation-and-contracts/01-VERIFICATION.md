# Phase 1 Verification — Foundation & Contracts

**Date:** 2026-12-30
**Status:** Verified (local checks green; live Docker/PostgreSQL check deferred to host Docker install / GitHub Actions CI)

## Verified Dependency Baseline (`backend/uv.lock`)

- Python `3.13.5` (CPython), `uv 0.14.0`
- `fastapi==0.170.5`, `starlette==1.11.2`, `uvicorn==0.58.0`
- `pydantic==2.14.4`, `pydantic-settings==2.16.4`
- `sqlalchemy==2.0.59`, `alembic==1.20.1`, `psycopg==3.3.11` (`psycopg-binary==3.3.11`)
- `httpx==0.29.0`, `itsdangerous==2.2.0`, `python-json-logger==4.2.0`
- `opentelemetry-api==1.46.2`, `opentelemetry-sdk==1.46.2`, `opentelemetry-instrumentation-fastapi==0.67b2`
- Dev: `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `aiosqlite==0.22.1`, `ruff==0.17.8`, `mypy==1.20.2`

## Checks Executed

| Check | Command | Result |
|---|---|---|
| Lint | `ruff check .` | **PASS** — `All checks passed!` |
| Format | `ruff format --check .` | **PASS** — `41 files already formatted` |
| Strict typecheck | `mypy app` | **PASS** — `Success: no issues found in 35 source files` |
| Automated tests | `pytest backend/tests -v` | **PASS** — `13 passed in 3.73s` (auth, OAuth, dev-seed prod guard, key lifecycle, cross-tenant isolation, `organization_id` table check) |
| OpenAPI export | `python -m app.scripts.export_openapi` | **PASS** — wrote `contracts/openapi/openapi.json` |
| Alembic Postgres DDL | `alembic upgrade head --sql` | **PASS** — emitted full PostgreSQL DDL including `context_records.search_vector tsvector` generated column and `GIN` index |

## Not Executed Locally (Known Host Gap)

- `docker compose up --build` — **not run** because Docker Desktop is not installed on this Windows host.
- Live PostgreSQL `alembic upgrade head / downgrade base / upgrade head` and `pytest` with `TEST_DATABASE_URL` — configured and enforced in `.github/workflows/ci.yml` (`postgres:17-alpine` service container).

## Minor Shortcuts / Deferrals Noted

- `app/core/telemetry.py`: OTLP network exporter deferred until Phase 7 monitoring stack is selected (`shortcut:` comment added).
- `app/workers/main.py`: idle shutdown-aware worker loop stub; `FOR UPDATE SKIP LOCKED` polling on `indexing_jobs` lands in Phase 2.
