# Phase 4: Sync, Invalidation & Impact - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-30
**Phase:** 04-sync-invalidation-and-impact
**Areas discussed:** Incremental Sync Engine, GitHub PR Webhooks & Branch Isolation, Impact Graph & Freshness Rules, Warning Delivery & Multi-Actor Ack Model, Multi-User/Multi-Agent MVP Gate E2E & GSD Graphify Setup

---

## Incremental Sync Engine

| Option | Description | Selected |
|--------|-------------|----------|
| Snapshot SHA-256 diff + parent AST reuse (Recommended) | Fetch target snapshot once, hash files, Tree-sitter parse only added/modified files, clone unchanged entities from parent commit, handle merges/force-pushes uniformly | ✓ |
| GitHub Compare API + selective file fetch | Call `/compare/{base}...{head}` and fetch only changed files, fallback to full tarball on force-push or >250 files | |
| Hybrid Compare metadata + Snapshot SHA-256 diff | Universal snapshot SHA-256 AST reuse enriched with GitHub Compare API rename/parent metadata | |

**User's choice:** Snapshot SHA-256 diff + parent AST reuse
**Notes:** Works identically across GitHub tarballs and local directory fixtures without requiring a `git` binary.

---

## GitHub PR Webhooks & Branch Isolation

| Option | Description | Selected |
|--------|-------------|----------|
| Same-repo PR head branch (`opened`, `synchronize`, `reopened`) (Recommended) | Index `pull_request.head.sha` under `head.ref` against prior branch watermark or `base.sha`; ignore external fork PRs (`head.repo.id != base.repo.id`) | ✓ |
| Virtual PR ref (`pr/{number}`) including forks | Index all PRs under synthetic `pr/{number}` branch including external forks | |
| Push-only in Phase 4 | Ignore `pull_request` webhooks and rely solely on branch push events | |

**User's choice:** Same-repo PR head branch (`opened`, `synchronize`, `reopened`), ignoring untrusted external fork PRs.
**Notes:** Preserves tenant/secret safety while fulfilling Phase 2's deferred `pull_request` trigger promise.

---

## Impact Graph & Freshness Rules

| Option | Description | Selected |
|--------|-------------|----------|
| Tiered signature vs body + bounded NetworkX BFS (`max_depth=3`) (Recommended) | Deleted/signature-changed entity marks direct context `invalidated` & up to 3-hop importers `needs_revalidation`; body-only edit marks direct + 1-hop `needs_revalidation`; untouched stay `current`; superseded report `historical` | ✓ |
| Aggressive transitive invalidation (unbounded depth) | Any file edit marks direct context `invalidated` and all transitive importers `needs_revalidation` | |
| Direct 1-hop importers only | Flag direct contexts and immediate 1-hop file importers without multi-hop traversal | |

**User's choice:** Tiered signature vs body + bounded NetworkX BFS (`max_depth=3`).
**Notes:** `content_sha256` in `CodeEntity.metadata_json` enables signature-vs-body distinction without changing `code_entities` columns.

---

## Warning Delivery, Multi-Actor Ack Model & UI Surface

| Option | Description | Selected |
|--------|-------------|----------|
| Pull-based REST/MCP + inline retrieval/recovery warnings + per-actor/task `impact_acknowledgements` (Alembic `0002`) + minimal Next.js badges | Supports unlimited concurrent users/agents acknowledging warnings independently; surfaces `freshness_status` & impact warnings in REST/MCP and `/repos/[id]` UI; defers SSE/WebSockets to Phase 6 | ✓ |
| Single team-wide ack on `ImpactResult` | First actor to acknowledge clears warning repo-wide | |
| Backend & MCP pull-only (no frontend UI updates in Phase 4) | Defer all UI freshness/impact display to Phase 6 | |

**User's choice:** Pull-based REST/MCP + inline warnings + minimal Next.js badges + per-actor/per-task `impact_acknowledgements` (`0002` migration).
**Notes:** Refined during Branch 5 follow-up so `N` developers and `M` agents never hide warnings from one another when acknowledging.

---

## MVP Gate E2E Harness & GSD Graphify / Planning Setup

| Option | Description | Selected |
|--------|-------------|----------|
| In-process `N`-user / `M`-agent MCP + signed webhook `pytest` E2E suite + normalize `.planning/` metadata & enable `/gsd-graphify` | Parameterized multi-user/multi-agent CI proof test (not capped to 2 users/agents), clean `gsd-tools` Phase 4 resolution, and knowledge graph activation | ✓ |
| Leave `.planning/` metadata & graphify untouched | Write `04-CONTEXT.md` and `PLAN.md` without normalizing config/roadmap or enabling graphify | |
| Both `pytest` E2E suite AND Docker Compose + Playwright browser E2E in Phase 4 | Add container/browser E2E gate in Phase 4 instead of Phase 6 | |

**User's choice:** Option 1, explicitly requiring no artificial limit on the number of users and agents (`N` users × `M` agents).
**Notes:** Confirmed per-actor/per-task acknowledgement table (`0002`) and parameterized `N`-user / `M`-agent test harness.

---

## the agent's Discretion

- Dialect-portable SQL batching for `stable_key` cross-commit joins (PostgreSQL 17 + SQLite).
- Exact Tailwind badge/panel layout on `frontend/src/app/repos/[id]/page.tsx` respecting accessible non-color status text (`NFR-010`).

## Deferred Ideas

- SSE / WebSocket real-time push & outbound agent webhooks (`REQ-048`, `REQ-085` -> Phase 6).
- Sandboxed external fork PR indexing (post-MVP).
