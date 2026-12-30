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
8. `check_context_freshness` *(baseline commit equality; full diff traversal in Phase 4)*
9. `get_agent_activity`
10. `analyze_change_impact` *(contract stub → live in Phase 4)*
11. `acknowledge_impact_warning` *(contract stub → live in Phase 4)*

## Resources
- `maccs://repos/{repo_id}/overview`
