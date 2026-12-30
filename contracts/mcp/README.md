# MCP Contracts

## Transports (Phase 3)
- **Streamable HTTP:** Mounted on FastAPI at `/mcp` — requires `Authorization: Bearer maccs_ak_<prefix>_<secret>`.
- **stdio:** Run `python -m app.integrations.mcp.stdio` with `MACCS_API_URL` (default `http://localhost:8000`) and `MACCS_API_KEY`.

Both transports share `app/integrations/mcp/server.py` and delegate strictly to `/api/v1/*` with zero duplicated AuthZ or business logic.

## Tools
1. `get_repository_overview`
2. `retrieve_project_context`
3. `search_code_symbols`
4. `get_dependency_context`
5. `save_context` *(agents default to `unverified`/`proposed`; secret-scanned)*
6. `save_checkpoint` *(keyed by `(repository_id, branch, task_id)`; `working_tree_dirty`)*
7. `recover_checkpoint`
8. `check_context_freshness` *(commit-relative 5-state `FreshnessStatus`: `current`, `needs_revalidation`, `invalidated`, `historical`, `unknown` via `/api/v1/contexts/{context_id}`)*
9. `get_agent_activity`
10. `analyze_change_impact` *(live NetworkX reverse-dependency warnings via `GET /api/v1/impact/{repository_id}` with optional `commit_sha`, `branch`, `task_id`, `unacknowledged_only`)*
11. `acknowledge_impact_warning` *(per-actor/per-task acknowledgement via `POST /api/v1/impact/{impact_id}/acknowledge` with optional `task_id`)*

## Resources
- `maccs://repos/{repo_id}/overview`
