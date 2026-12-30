# MACCS Project State

**Last updated:** 2026-12-30
**Current Phase:** Phase 4 — Sync, Invalidation & Impact — **MVP Gate** (ready for `/gsd-discuss-phase 4`)
**Status:** Phases 1–3 complete (25/25 pytest, strict mypy, ruff, OpenAPI, Next.js build green).

## Locked Decisions

- **Product / Engine:** MACCS / SCI
- **Deployment:** Self-hosted first (Docker Compose, multi-tenant schema preserved)
- **MVP Languages:** TypeScript / JavaScript (Tree-sitter TS/TSX/JS/JSX)
- **MVP Retrieval:** Exact file/symbol + PostgreSQL FTS (`pgvector` + configurable embeddings deferred to Phase 5)
- **MCP Transport:** Streamable HTTP + stdio thin adapter (Cursor, Claude Code, Antigravity, VS Code)
- **Auth & Isolation:** GitHub OAuth (users) + scoped hashed agent API keys + centralized app-layer AuthZ
- **Git Provider:** GitHub-only MVP (GitHub App + webhooks)
- **Stack Policy:** Latest compatible GA versions pinned in `backend/uv.lock` (Python `3.13`, FastAPI `0.170.5`, SQLAlchemy `2.0.59`, Alembic `1.20.1`, psycopg `3.3.11`)
- **Status Model Split:** `verification_status` separate from commit-relative `freshness_status`
- **Webhook Idempotency Gate:** 100% deterministic replay pass rate (upgraded from PRD's 95%)
- **Checkpoints:** Include stable `task_id` and optional `working_tree_dirty` flag

## Progress

- [x] Stage 0 analysis & gap/contradiction review
- [x] Stage 0 decisions confirmed by user
- [x] `.planning/` initialized (`PROJECT.md`, `config.json`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`)
- [x] Phase 1 — Foundation & Contracts *(see `01-VERIFICATION.md`)*
- [x] Phase 2 — GitHub & TS/JS Indexing *(see `02-VERIFICATION.md`)*
- [x] Phase 3 — Shared Context, Checkpoints & MCP *(see `03-VERIFICATION.md`)*
- [ ] Phase 4 — Sync, Invalidation & Impact *(MVP Gate)*
- [ ] Phase 5 — Context Optimization & Evals
- [ ] Phase 6 — Visual Intelligence & Analytics
- [ ] Phase 7 — Hardening & Production v1

## Next Action

Run `/gsd-discuss-phase 4` to align on incremental commit diffing, NetworkX downstream impact traversal, `pull_request` events, stale/revalidation warnings, and the Phase 4 MVP Gate E2E test.
