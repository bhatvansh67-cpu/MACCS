# Phase 8 Context — Local Dev Experience & Self-Serve Onboarding

**Phase:** 8 of 8
**Date:** 2027-01-02
**Status:** Discussed & locked — ready for `/gsd-execute-phase 8`

## Locked Phase 8 Decisions

| Area | Decision | Detail |
|---|---|---|
| **Local `local://` Indexing Execution** | **Run in FastAPI `BackgroundTasks` in `ENV=development`** | Clicking **Trigger Indexing** on a `local://` repo executes `process_one_job` / `index_repository_snapshot` automatically without needing a separate worker terminal (keep worker `default_indexing_handler` supporting `local://` too so both paths share one helper). |
| **1-Click Dev Sign-in** | **Auto-seed on first `POST /api/v1/auth/dev-login`** | If `maccs-dev` org does not exist yet, `dev-login` runs `seed_database(db)` automatically before minting `maccs_session`. Still hard-refuses (`403`) whenever `ENV == "production"` or `MACCS_DEV_SEED == false`. |
| **`local://` Path Guard** | **Only `ENV == "development"`; reject `..` traversal & non-existent dirs** | Hard-blocked in `staging` and `production` (`403`/`ValueError`), must resolve to an existing directory (`Path.is_dir()`). |
| **Self-Serve UI on `/`** | **Compact "Connect Repository" form + minimal "Agent API Keys" panel** | Users can connect repos (with optional `local://` path when dev mode is active), create agents/keys (`maccs_ak_` shown once to copy), and list/revoke keys directly from `/`. |
