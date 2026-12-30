# Phase 3 Plan — Shared Context, Checkpoints & MCP

**Phase:** 3 of 7 (PRD Release R1)
**Context:** [03-CONTEXT.md](./03-CONTEXT.md)

## Wave Breakdown

### Wave 1 — Deps & Inspection
- Add `mcp` Python SDK to `backend/pyproject.toml`, sync `backend/uv.lock`, confirm installed API

### Wave 2 — Context, Retrieval & Checkpoint Domain Services
- `backend/app/intelligence/token_estimator.py` (`approx_chars_4`)
- `backend/app/domain/context/{__init__,service}.py` (secret guard, verification authority, `supersedes_id` history, exact+FTS retrieval, `retrieval_events` logging)
- `backend/app/domain/checkpoints/{__init__,service}.py` (secret guard, `(repo, branch, task_id)` save/latest/recover, `working_tree_dirty`, `task_entity_links`)

### Wave 3 — REST Parity & Thin MCP Adapter
- `backend/app/schemas/{context,checkpoints}.py`
- `backend/app/api/v1/{contexts,checkpoints}.py`, additions to `repositories.py` (`symbols`, `dependencies`, `activity`), update `router.py`
- `backend/app/integrations/mcp/{__init__,server,stdio}.py` (Streamable HTTP mounted on FastAPI `/mcp` + `stdio` CLI calling REST with `MACCS_API_KEY`)
- Update `contracts/mcp/README.md` & regenerate `contracts/openapi/openapi.json`

### Wave 4 — Minimal Next.js Dashboard (`frontend/`)
- `npm` + Next.js App Router + TypeScript + Tailwind CSS
- Pages: `/` (sign-in + repos/index overview) and `/repos/[id]` (branches, context explorer + verify/dispute, checkpoints & activity)
- Wire `frontend` into `infra/compose/docker-compose.yml` and `.github/workflows/ci.yml`

### Wave 5 — Tests & Verification
- `backend/tests/test_context_and_checkpoints.py`, `backend/tests/test_mcp_server.py`
- `ruff check`, `ruff format --check`, `mypy app`, `pytest -v`, OpenAPI export, `frontend` `npm run build`
- Write `03-VERIFICATION.md` and update `STATE.md`
