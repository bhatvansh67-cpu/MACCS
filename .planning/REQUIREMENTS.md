# MACCS Requirements

Scoped requirements reconciled from `Shared_Context_Intelligence_PRD.md` (§7–§10) and `Shared_Context_Intelligence_TRD.md`, updated for the locked Stage 0 decisions.

**Priority legend:**
- **P0 (MVP):** Required to pass the 2-dev / 2-agent MVP Gate (end of Phase 4).
- **P1 (v1):** Production-capable release (Phases 5–7).
- **P2 (Deferred):** Post-v1 enhancements.

---

## 1. Identity, Organizations & Access (`FR-001`–`FR-007`)

- [ ] **REQ-001** *(P0, FR-001)* — GitHub OAuth sign-in, user accounts, and organization/workspace membership.
- [ ] **REQ-002** *(P0, FR-002)* — Connect GitHub repositories via GitHub App installation with least-privilege permissions.
- [ ] **REQ-003** *(P0, FR-003)* — Centralized app-layer AuthZ enforcing `organization_id` and repository scope on every API, MCP, and worker data path.
- [ ] **REQ-004** *(P0, FR-004)* — Record repository identity, provider (`github`), default branch, and installation ownership.
- [ ] **REQ-005** *(P0, FR-005)* — Revoke repository installations and scoped agent API keys (`DELETE` / revoke endpoints).
- [ ] **REQ-006** *(P0/P1, FR-006)* — Basic structured audit records for auth, repo connect/revoke, context writes, and agent actions (P0 baseline); full searchable audit log & export (P1).
- [ ] **REQ-007** *(P1, FR-007)* — Configurable data retention and deletion/tombstoning workflow (resolving immutability vs. erasure policy).

## 2. Repository Indexing & Code Intelligence (`FR-010`–`FR-019`)

- [ ] **REQ-010** *(P0, FR-010)* — Snapshot & index repository files at a specific commit SHA with safe size/symlink/binary guards.
- [ ] **REQ-011** *(P0, FR-011)* — Detect TypeScript/JavaScript (`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`) and exclude `.git`, `node_modules`, build/vendor, binary, and secret files.
- [ ] **REQ-012** *(P0, FR-012)* — Parse TS/JS files with Tree-sitter into files, modules, exports, classes, functions, methods, and syntax relationships.
- [ ] **REQ-013** *(P0, FR-013)* — Persist stable source locations (path, line/col span) and deterministic symbol IDs in `code_entities`.
- [ ] **REQ-014** *(P0, FR-014)* — Extract static imports/re-exports/require edges into `dependency_edges` with `edge_type`, `evidence_source`, and `confidence`.
- [ ] **REQ-015** *(P0, FR-015)* — Associate all indexed entities and edges with `branch` and `commit_sha`.
- [ ] **REQ-016** *(P0, FR-016)* — Incrementally re-index changed, added, deleted, and renamed files per commit (moved into MVP Phase 4).
- [ ] **REQ-017** *(P1, FR-018)* — Track parsing coverage, skipped files, and unresolved imports in indexing status/API.
- [ ] **REQ-018** *(P1, FR-017)* — SCIP definitions/references integration for TypeScript (Phase 7).
- [ ] **REQ-019** *(P2, FR-019)* — Additional language analyzers (Python, Go, etc.).

## 3. Shared Context & Knowledge Records (`FR-020`–`FR-027`)

- [ ] **REQ-020** *(P0, FR-020)* — Structured `context_records` with `context_type`, `content`, `structured_payload`, `source_type`, and `source_reference`.
- [ ] **REQ-021** *(P0, FR-021)* — Separate `verification_status` (`verified | proposed | unverified | historical | conflicted`) from commit-relative `freshness_status` (`current | needs_revalidation | invalidated | historical | unknown`).
- [ ] **REQ-022** *(P0, FR-022)* — Associate records via normalized join tables (`context_entity_links`) with repository, branch, commit, files, and symbols.
- [ ] **REQ-023** *(P0, FR-023)* — Record creator (user/agent), timestamps, optional confidence, and verification metadata.
- [ ] **REQ-024** *(P0, FR-025)* — Preserve history on updates/invalidations via `supersedes_id` and `invalidated_by_commit` (never silently overwrite).
- [ ] **REQ-025** *(P1, FR-024)* — Support shared repository scope and private developer/session scope.
- [ ] **REQ-026** *(P1, FR-026)* — Authorized verify/dispute workflow and `context_conflicts` tracking.
- [ ] **REQ-027** *(P1, FR-027)* — Structured decision rationale and rejected alternatives.

## 4. Persistent Memory & Checkpoints (`FR-030`–`FR-036`)

- [ ] **REQ-030** *(P0, FR-030)* — Save structured checkpoints keyed by stable `task_id` (plus repo, branch, commit, developer, agent, session).
- [ ] **REQ-031** *(P0, FR-031)* — Include `task_title`, `task_objective`, `completed_work`, `modified_files`, `modified_symbols`, `decisions`, `blockers`, `unresolved_questions`, `dependencies`, `next_steps`, and optional `working_tree_dirty` flag.
- [ ] **REQ-032** *(P0, FR-032)* — Normalized link table (`checkpoint_entity_links`) associating checkpoints with affected files/symbols.
- [ ] **REQ-033** *(P0, FR-033)* — Retrieve latest checkpoint scoped by `repository_id` + `branch` + `task_id` (or agent/developer) after session restart.
- [ ] **REQ-034** *(P0, FR-034)* — Compare checkpoint `commit_sha` against current branch HEAD/index watermark (including merge/force-push detection).
- [ ] **REQ-035** *(P0, FR-035)* — Flag modified/invalidated checkpoint assumptions as `needs_revalidation` in recovery summary.
- [ ] **REQ-036** *(P1, FR-036)* — Checkpoint version history and supersession browsing.

## 5. Synchronization & Change Impact (`FR-040`–`FR-048`)

- [ ] **REQ-040** *(P0, FR-040)* — Receive GitHub webhooks with HMAC signature verification (`X-Hub-Signature-256`) and raw payload size limits.
- [ ] **REQ-041** *(P0, FR-041)* — Persist `webhook_deliveries` with unique delivery ID; process duplicates and out-of-order events idempotently (**100%** deterministic replay pass rate).
- [ ] **REQ-042** *(P0, FR-042)* — Identify changed files and symbols per commit (including renames, deletions, merge commits, and force-push reconciliation).
- [ ] **REQ-043** *(P0, FR-043)* — Evaluate/mark linked context records as `needs_revalidation` or `invalidated` without erasing prior `verification_status`.
- [ ] **REQ-044** *(P0, FR-044)* — Traverse downstream static dependency graph via NetworkX (promoted from P1 to satisfy MVP proof scenario).
- [ ] **REQ-045** *(P0, FR-045)* — Map impacted entities to active `task_entity_links` / checkpoints / agents (promoted for MVP proof scenario).
- [ ] **REQ-046** *(P0, FR-047)* — Isolate branch-specific context from default branch context.
- [ ] **REQ-047** *(P0, FR-048)* — Expose sync status and `last_indexed_commit` watermark per branch.
- [ ] **REQ-048** *(P1, FR-046)* — Push/subscription notifications (SSE/WebSocket/webhook) in addition to pull polling.

## 6. Retrieval & Token Optimization (`FR-050`–`FR-060`)

- [ ] **REQ-050** *(P0, FR-050)* — Task-aware retrieval returning bounded context package with provenance, `verification_status`, `freshness_status`, and commit basis.
- [ ] **REQ-051** *(P0, FR-051)* — Deterministic exact file/symbol lookup combined with PostgreSQL Full-Text Search (FTS) for MVP.
- [ ] **REQ-052** *(P0, FR-057 basic)* — Basic token estimator (`estimated_tokens`) and `retrieval_events` logging on every retrieval request (promoted for MVP proof scenario).
- [ ] **REQ-053** *(P1, FR-050 semantic)* — `pgvector` + configurable embedding provider (env-configured model/dimension) with hybrid FTS + vector retrieval.
- [ ] **REQ-054** *(P1, FR-052)* — Weighted ranking (relevance, exact match, dependency distance, freshness, provenance, verification, scope) with hard tenant/permission/freshness gates.
- [ ] **REQ-055** *(P1, FR-053)* — Deduplication preserving distinct branch/status/conflict states.
- [ ] **REQ-056** *(P1, FR-054)* — Lossless structured compression preserving signatures, paths, commits, rationale, blockers, and uncertainty.
- [ ] **REQ-057** *(P1, FR-055)* — Delta retrieval using deterministic `previous_package_version`.
- [ ] **REQ-058** *(P1, FR-056)* — Configurable token budgets with explicit overflow warnings (never silently drop critical constraints).
- [ ] **REQ-059** *(P1, FR-058/059)* — Baseline comparison, cache hit metrics, latency, and quality guardrails.
- [ ] **REQ-060** *(P2, FR-060)* — Per-item selection/exclusion explanations.

## 7. Dashboard & Visual Intelligence (`FR-070`–`FR-077`)

- [ ] **REQ-070** *(P0 minimal)* — Minimal web dashboard showing connected repos, index/sync status, shared context records, and agent/checkpoint activity (promoted to support MVP usability).
- [ ] **REQ-071** *(P1, FR-070/071)* — Interactive Cytoscape.js bounded subgraph with changed & potentially affected nodes.
- [ ] **REQ-072** *(P1, FR-072/073)* — Freshness/conflict views, human verify/dispute UI, and task-to-component mapping.
- [ ] **REQ-073** *(P1, FR-074)* — Token usage, cache hit, and retrieval analytics views.
- [ ] **REQ-074** *(P1, FR-076/077)* — Filtering, neighborhood expansion, keyboard accessibility, non-color status indicators, and coverage/uncertainty display.
- [ ] **REQ-075** *(P2, FR-075)* — Unified commit/context/checkpoint timeline.

## 8. Agent Integrations & APIs (`FR-080`–`FR-086`)

- [ ] **REQ-080** *(P0, FR-080)* — Versioned REST API (`/api/v1`) with Pydantic validation, OpenAPI docs, pagination, and structured error codes (including AuthZ/revoke/search/freshness/activity/ack endpoints for parity with MCP).
- [ ] **REQ-081** *(P0, FR-081)* — MCP server exposing documented tools & resources via **both Streamable HTTP and stdio** as a thin wrapper over backend services.
- [ ] **REQ-082** *(P0, FR-082)* — Scoped agent registration & API key lifecycle (issue, list, rotate, revoke).
- [ ] **REQ-083** *(P0, FR-083/084)* — Core MCP/REST ops: `register_agent`, `get_repository_overview`, `retrieve_project_context`, `search_code_symbols`, `get_dependency_context`, `save_context`, `save_checkpoint`, `recover_checkpoint`, `check_context_freshness`, `analyze_change_impact`, `get_agent_activity`, `acknowledge_impact_warning`.
- [ ] **REQ-084** *(P0, FR-086)* — API and MCP versioning & compatibility policy + contract tests.
- [ ] **REQ-085** *(P1, FR-085)* — Webhook/subscription management for agents.

## 9. Non-Functional & Security Requirements

- **NFR-001** Tenant & repo isolation verified by automated cross-tenant tests.
- **NFR-002** Secret scanning/redaction on ingestion & context writes (never store tokens/keys in shared memory, checkpoints, or logs).
- **NFR-003** TLS in transit; encryption at rest via host/deployment infra; secrets via env/secrets manager.
- **NFR-004** Webhook signature verification & replay protection.
- **NFR-005** Idempotent, retryable indexing & webhook jobs with bounded exponential backoff; never advance branch watermark prematurely.
- **NFR-006** Prompt-injection defense: treat all code, comments, context, and checkpoints as untrusted data.
- **NFR-007** Performance targets (validated on benchmark TS/JS repo): `< 500 ms` p95 cached retrieval, `< 2 s` p95 standard retrieval, `< 1 s` p95 webhook ack.
- **NFR-008** Docker Compose portability (single command local boot: API, worker, Postgres, frontend).
- **NFR-009** OpenTelemetry structured logs, traces, and metrics (no raw secrets/private source logged by default).
- **NFR-010** Keyboard-accessible dashboard with non-color status labels/icons/line styles.
