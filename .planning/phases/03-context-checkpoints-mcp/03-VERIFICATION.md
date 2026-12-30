# Phase 3 Verification — Shared Context, Checkpoints & MCP

**Date:** 2026-12-30
**Status:** Verified (backend, MCP, and Next.js frontend all green)

## New Locked Dependencies
- Backend (`backend/uv.lock`): `mcp==1.30.0` (+ `sse-starlette==5.0.1`, `httpx-sse==0.4.3`)
- Frontend (`frontend/package-lock.json`): Next.js `15.5.31`, React `19.x`, TypeScript `5.8`, Tailwind CSS `4.1`

## Checks Executed

| Check | Result |
|---|---|
| `ruff check .` | **PASS** — `All checks passed!` |
| `ruff format --check .` | **PASS** — `73 files already formatted` |
| `mypy app` (strict) | **PASS** — `Success: no issues found in 62 source files` |
| `pytest backend/tests -v` | **PASS** — `25 passed in 8.95s` (0 warnings) |
| `export_openapi` | **PASS** — refreshed `contracts/openapi/openapi.json` |
| `frontend` `npm run typecheck` | **PASS** — zero TypeScript errors |
| `frontend` `npm run build` | **PASS** — `/` (1.8 kB), `/repos/[id]` (2.15 kB) built cleanly |

## Bug Caught & Fixed During Verification
- `backend/app/domain/checkpoints/service.py`: `get_latest_checkpoint` now falls back to `branch_id IS NULL` when `branch_name == repository.default_branch` on an unindexed repo (no `branches` row yet), so default-branch checkpoints remain recoverable before initial indexing completes.

## Minor Notes / Risks
- `npm install` reported 2 audit vulnerabilities in transitive dependencies (not touched with `--force` to avoid breaking Next 15/React 19 pins).
- Live Postgres FTS (`ts_rank_cd` + `GIN` index) and browser OAuth flow have not been executed locally (Docker Desktop / GitHub OAuth app not configured on this host); Postgres CI runs real `postgres:17-alpine`.
- Phase 4 will replace the baseline `freshness_status` check and the 2 MCP impact contract stubs (`analyze_change_impact`, `acknowledge_impact_warning`) with NetworkX downstream traversal and incremental commit diffing.
