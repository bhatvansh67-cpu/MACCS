# Phase 3 Context — Shared Context, Checkpoints & MCP

**Phase:** 3 of 7 (PRD Release R1)
**Date:** 2026-12-30
**Status:** Discussed & locked — ready for `/gsd-plan-phase 3`

## Phase Goal

Deliver persistent shared context records with provenance and immutable history, deterministic exact file/symbol + PostgreSQL FTS retrieval (with token estimates & `retrieval_events` telemetry), resumable task checkpoints (`task_id`, `working_tree_dirty`), full `/api/v1` REST parity, a thin MCP server supporting **Streamable HTTP (`/mcp`) and stdio**, and a minimal **Next.js** dashboard (`frontend/`).

## Locked Phase 3 Implementation Decisions

| Area | Decision | Detail |
|---|---|---|
| **Frontend Dashboard** | **`npm` + Next.js App Router + TypeScript + Tailwind CSS** | Minimal MVP UI: GitHub OAuth sign-in, connected repos & branch/index status, context browser (filter/inspect/verify/dispute), and agent/checkpoint activity. Loading/empty/error states included. |
| **MCP Wiring** | **Streamable HTTP mounted on FastAPI (`/mcp`) + thin `stdio` CLI (`python -m app.integrations.mcp.stdio`)** | Both authenticate via `maccs_ak_` API key and reuse backend REST/services — zero duplicated business or AuthZ logic. Compatible with Cursor, Claude Code, Antigravity, and VS Code. |
| **Token Estimation** | **Fast `chars / 4` approximation** (`estimation_method: "approx_chars_4"`) | Zero extra dependencies; clearly separated from future provider-reported `actual_tokens` (Phase 5). |
| **Verification Authority** | **Agents default to `unverified` / `proposed`; only human org users can mark `verified` or `conflicted`** | Strict TRD §5.4 rule: AI-generated claims are never silently promoted to `verified`. Updates create a new record linked via `supersedes_id` rather than overwriting history. |
| **Secret Scanning on Writes** | **Reuse Phase 2 `scan_for_secrets()` to reject (`422`) writes containing hardcoded secrets** | Applies to context record `title`/`content`/`structured_payload` and all checkpoint text/list fields (enforces NFR-002). |
| **Retrieval Strategy (MVP)** | **Exact file/symbol match + PostgreSQL FTS (`plainto_tsquery` + `ts_rank_cd`)** | Dialect-safe fallback (`ILIKE` / token matching) on SQLite unit tests so CI runs real Postgres FTS while local unit tests stay fast. Returns bounded package with provenance, `verification_status`, `freshness_status` (baseline `"unknown"` or `"current"` until Phase 4 commit diff engine), commit basis, and `estimated_tokens`. Every call logs a `retrieval_events` row. |
| **Checkpoints** | **Keyed by `(repository_id, branch, task_id)` + `working_tree_dirty` flag** | Saving a new checkpoint for the same `(repo, branch, task_id)` auto-links `supersedes_id` to the prior one. Recovery returns latest checkpoint + branch index watermark + explicit note when `working_tree_dirty=true` (full commit-diff revalidation lands in Phase 4). |

## API & MCP Additions in Phase 3

### REST (`/api/v1`)
- `POST /api/v1/contexts` — publish context record (secret scan + provenance + auto `supersedes_id`)
- `GET /api/v1/contexts` — list/filter context records (org/repo/branch/type/status)
- `GET /api/v1/contexts/{id}` — inspect record + provenance + linked entities
- `POST /api/v1/contexts/{id}/verify` — human-only verify/dispute (`verified` / `conflicted` / `historical`)
- `POST /api/v1/contexts/retrieve` — exact + FTS bounded context package + `estimated_tokens` + `retrieval_events` log
- `GET /api/v1/repositories/{id}/symbols` — exact file/symbol lookup (`search_code_symbols`)
- `GET /api/v1/repositories/{id}/dependencies` — direct dependencies for file/symbol (`get_dependency_context`)
- `GET /api/v1/repositories/{id}/activity` — authorized agent sessions, context updates, and checkpoints (`get_agent_activity`)
- `POST /api/v1/checkpoints` — save task checkpoint (secret scan + `task_id` + `working_tree_dirty`)
- `GET /api/v1/checkpoints/latest` — latest checkpoint scoped by `repository_id`, optional `branch`, optional `task_id`
- `POST /api/v1/checkpoints/recover` — recover latest checkpoint with commit watermark comparison stub (full diff in Phase 4)

### MCP Tools & Resources (`contracts/mcp/`)
Core tools exposed via both `/mcp` (Streamable HTTP) and `stdio`:
- `get_repository_overview`, `retrieve_project_context`, `search_code_symbols`, `get_dependency_context`, `save_context`, `save_checkpoint`, `recover_checkpoint`, `check_context_freshness` (baseline), `get_agent_activity`. *(Phase 4 completes `analyze_change_impact` & `acknowledge_impact_warning` live traversal; Phase 3 documents clean contract stubs so tool names stay stable.)*
Resources: `maccs://repos/{repo_id}/overview`, `maccs://repos/{repo_id}/branches/{branch}/context`, `maccs://repos/{repo_id}/decisions`.

## New Dependencies
- Backend (`backend/uv.lock`): `mcp` (official Python MCP SDK — verify latest GA version on Python 3.13)
- Frontend (`frontend/package-lock.json`): `next`, `react`, `react-dom`, `typescript`, `tailwindcss`

## Explicitly Out of Scope for Phase 3 (Redirected)
- Incremental commit diffing, NetworkX downstream traversal, live stale/revalidation warnings, `pull_request` webhook handling → **Phase 4**
- `pgvector` embeddings, weighted ranking, deduplication, compression, token budgets, delta caching → **Phase 5**
- Cytoscape.js interactive graph UI, conflict resolution UI, full token analytics charts → **Phase 6**

## Verification Criteria for Phase 3 Complete
1. Agents cannot self-mark context as `verified` (defaults to `unverified`/`proposed`); human users can verify/dispute; updates preserve history via `supersedes_id`.
2. Context and checkpoint writes containing hardcoded secrets return `422` and persist nothing.
3. Exact file/symbol + FTS retrieval returns bounded packages with provenance, `estimated_tokens`, `estimation_method`, commit basis, and writes a `retrieval_events` row.
4. Checkpoints save and recover by `(repository_id, branch, task_id)`, preserve `working_tree_dirty`, and supersede prior entries cleanly.
5. Cross-tenant isolation verified across contexts, checkpoints, symbols, dependencies, and activity endpoints.
6. MCP server tools work end-to-end against backend services (unit/integration test for tool dispatch + Streamable HTTP/stdio contract docs in `contracts/mcp/`).
7. `frontend/` builds cleanly (`npm run build`) with sign-in, repo/branch status, context explorer, and activity views.
8. `ruff`, `mypy`, `pytest`, OpenAPI export, and `frontend` lint/typecheck/build all pass.
