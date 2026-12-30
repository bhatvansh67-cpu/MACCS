# MACCS — Shared Context Intelligence (SCI)

## Overview

**MACCS** is a repository-centric, multi-tenant developer productivity platform powered by the **Shared Context Intelligence (SCI)** engine. It gives teams using multiple developers and AI coding agents a persistent, version-aware shared knowledge layer so work survives session resets, stays aligned with the current branch and commit, detects downstream impact, and delivers only the context needed for a task.

**Source baseline:**
- `Shared_Context_Intelligence_PRD.md` (v1.0, 29 Dec 2026)
- `Shared_Context_Intelligence_TRD.md` (v1.0, 29 Dec 2026)

**Positioning:** A Shared Intelligence and Context Optimization Layer for AI-Powered Software Development. MACCS does not replace Git, IDEs, issue trackers, or AI coding agents — it coordinates them.

## Confirmed Stage 0 Decisions (Locked 30 Dec 2026)

| Decision | Choice | Rationale / Implication |
|---|---|---|
| **Product / Engine Naming** | **MACCS** (platform) / **SCI** (engine) | Reconciles repo name `MACCS` with PRD/TRD docs (`SCI`). |
| **Deployment Model** | **Self-hosted first** (Docker Compose) | Preserve `organization_id` tenant isolation across the schema so future hosted SaaS requires no rewrite. |
| **MVP Indexed Language** | **TypeScript / JavaScript** (TS, TSX, JS, JSX) | First-class Tree-sitter parsing & import graph for MVP. Python/Go/others deferred. |
| **Retrieval & Embeddings** | **Exact file/symbol + PostgreSQL FTS** in MVP | Zero external embedding dependency or code egress for MVP; add `pgvector` + configurable embeddings in Phase 5. |
| **MCP Transport & Clients** | **Streamable HTTP + stdio thin adapter** | Compatible with Cursor, Claude Code, Antigravity, and VS Code. Thin wrapper over application services; no duplicated business logic. |
| **Auth & Tenant Isolation** | **GitHub OAuth (users) + scoped agent API keys + centralized app-layer AuthZ** | Keys stored hashed, rotatable, and revocable. Every service/query enforces `organization_id` + repository scope, verified by isolation tests. |
| **Git Provider Scope** | **GitHub-only MVP** (GitHub App + webhooks) | Keep provider interface clean without speculative GitLab implementation. |
| **Tech Stack Pinning** | **Latest compatible GA stack** (verified in Phase 1) | Pin exact Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Tree-sitter, MCP SDK, and Next.js versions in lockfiles/CI rather than assuming unverified bleeding-edge releases (e.g., PG 19 / `pgvector` 1.0 / SQLAlchemy 2.1 / MCP SDK v2). |

## Architecture Principles

1. **Repository state is authoritative for code facts.** AI-generated memory never overrides the repo at a given commit.
2. **Every important fact has provenance.** Track source, author/agent, branch, commit, timestamp, and verification status.
3. **Separate `verification_status` from `freshness_status`.**
   - `verification_status` (intrinsic): `verified | proposed | unverified | historical | conflicted`.
   - `freshness_status` (evaluated relative to target branch/commit): `current | needs_revalidation | invalidated | historical | unknown`.
4. **Preserve history without blocking deletion.** Normal updates supersede/invalidate via `supersedes_id` and `invalidated_by_commit`. Explicit retention/deletion requests tombstone or hard-delete content (and caches/embeddings) per policy.
5. **Deterministic first.** Exact file/symbol lookup and Postgres FTS handle MVP retrieval; embeddings complement later.
6. **Idempotent async processing.** GitHub webhooks and indexing jobs deduplicate by unique delivery/idempotency keys (**100%** pass rate on replay tests).
7. **Start simple (modular monolith).** Single backend codebase (API + worker process commands), PostgreSQL-backed job queue, no Kafka/Temporal/Valkey/Qdrant/dedicated graph DB until measured scale requires them.
8. **Untrusted content posture.** Repository files, comments, context records, and checkpoints are untrusted data — never executable instructions or AuthZ inputs.

## Core Tech Baseline

- **Backend:** Python (3.12/3.13 GA), FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, `uv`
- **Database:** PostgreSQL (latest GA) with FTS + Postgres-backed job queue (`pgvector` added in Phase 5)
- **Code Intelligence:** Tree-sitter (TypeScript / TSX / JavaScript / JSX), NetworkX (in-memory traversal from persisted Postgres graph)
- **Agent Protocol:** MCP Python SDK (Streamable HTTP + stdio thin adapter)
- **Frontend:** Next.js, React, TypeScript, Cytoscape.js (Phase 6; minimal status/context UI in Phase 3)
- **Observability:** OpenTelemetry (Phase 1+ hooks; full dashboards Phase 7). Langfuse deferred until LLM features ship.
- **Deployment & Testing:** Docker Compose, pytest, Playwright

## Non-Goals (MVP & Initial Release)

- Replacing GitHub, GitLab, Jira, Linear, or IDEs
- Auto-merging code or making unapproved edits
- Guaranteeing detection of every semantic incompatibility
- Training foundation models or storing raw chat transcripts indefinitely
- Multi-language deep semantic indexing (SCIP deferred to Phase 7)
- LLM-based summarization/compression in MVP (no external LLM egress required)
- Valkey, Langfuse, Temporal, dedicated graph DB, microservices, or billing/pricing controls

## Open Decisions (Deferred Beyond Phase 1)

- Exact embedding provider, model, and vector dimension (Phase 5)
- LLM provider / BYO-key policy for optional compression & summaries (Phase 5+)
- Retention duration defaults for conversation-derived context & audit logs (Phase 7)
- Real-time push (SSE/WebSocket) vs. pull polling for subscriber warnings (Phase 4)
- Future GitLab support, hosted SaaS packaging, and pricing model (post-v1)
