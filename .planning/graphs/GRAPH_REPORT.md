# Graph Report - MACCS  (2026-12-30)

## Corpus Check
- 116 files · ~49,638 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .example 1, (none) 1, .ini 1)

## Summary
- 1075 nodes · 2627 edges · 87 communities (68 shown, 19 thin omitted)
- Extraction: 88% EXTRACTED · 12% INFERRED · 0% AMBIGUOUS · INFERRED: 311 edges (avg confidence: 0.95)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c17c15b0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Repository
- ActorContext
- ts_js.py
- context/service.py
- app/main.py
- package.json
- workers/main.py
- backend
- v1/checkpoints.py
- v1/auth.py
- server.py
- security.py
- get_settings
- compilerOptions
- env.py
- Phase 1 Context — Foundation & Contracts
- Technical Requirements Document (TRD)
- Phase 2 Context — GitHub & TS/JS Indexing
- Phase 3 Context — Shared Context, Checkpoints & MCP
- Phase Details
- deps.py
- 8. Agent Integrations & APIs (`FR-080`–`FR-086`)
- Implementation Decisions
- Product Requirements Document (PRD)
- StatusBanner.tsx
- README.md
- test_security_and_config.py
- build_mcp_server
- test_auth_and_health.py
- MACCS Requirements
- frontend
- Phase 4: Sync, Invalidation & Impact - Discussion Log
- 7. Functional Requirements
- acknowledge_impact_warning
- api
- postgres
- MACCS — Shared Context Intelligence (SCI)
- 20. Implementation Sequence
- 8. Token and Context Optimization
- worker
- 6. Core User Journeys
- Phase 1 Verification — Foundation & Contracts
- 14. Release Plan
- 5. Users and Personas
- 5. Domain Model and Data Architecture
- environment
- healthcheck
- MACCS Project State
- 10. Success Metrics
- 11. API Design
- 14. Frontend and Graph Visualization
- 16. Security Architecture
- 17. Reliability and Scalability
- 18. Testing Strategy
- 7. Context Lifecycle
- 9. Change Impact and Freshness Engine
- broken.ts
- compilerOptions
- MCP Contracts
- services
- env_file
- MACCS — Shared Context Intelligence (SCI)
- 2. Product Vision and Positioning
- 8. MVP Scope
- 19. Team Development and Integration Contracts
- 21. Environment and Deployment
- 6. Indexing Pipeline
- 12. MCP Server Design
- 13. Git Provider Integration
- leaked.ts
- postcss.config.mjs
- maccs-backend

## God Nodes (most connected - your core abstractions)
1. `ActorContext` - 61 edges
2. `Repository` - 44 edges
3. `get_settings()` - 36 edges
4. `Base` - 32 edges
5. `UUIDPrimaryKeyMixin` - 30 edges
6. `TimestampMixin` - 26 edges
7. `MemberRole` - 25 edges
8. `record_audit()` - 23 edges
9. `require_repo_access()` - 23 edges
10. `build_mcp_server()` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Locked Phase 3 Implementation Decisions` --references--> `scan_for_secrets()`  [INFERRED]
  .planning/phases/03-context-checkpoints-mcp/03-CONTEXT.md → backend/app/intelligence/snapshot.py
- `Incremental Sync & AST Diffing` --references--> `CodeEntity`  [INFERRED]
  .planning/phases/04-sync-invalidation-and-impact/04-CONTEXT.md → backend/app/models/graph.py
- `Warning Delivery, Multi-Actor Ack Model & UI Surface` --references--> `ImpactResult`  [INFERRED]
  .planning/phases/04-sync-invalidation-and-impact/04-DISCUSSION-LOG.md → backend/app/models/graph.py
- `Multi-User / Multi-Agent (`N` × `M`) MVP Gate E2E Proof` --references--> `process_one_job()`  [INFERRED]
  .planning/phases/04-sync-invalidation-and-impact/04-CONTEXT.md → backend/app/workers/main.py
- `8. Agent Integrations & APIs (`FR-080`–`FR-086`)` --references--> `register_agent()`  [INFERRED]
  .planning/REQUIREMENTS.md → backend/app/api/v1/agents.py

## Import Cycles
- None detected.

## Communities (87 total, 19 thin omitted)

### Community 0 - "Repository"
Cohesion: 0.08
Nodes (42): receive_github_webhook(), _utcnow(), save_checkpoint(), index_repository_snapshot(), _utcnow(), verify_github_signature(), Base, SoftDeleteMixin (+34 more)

### Community 1 - "ActorContext"
Cohesion: 0.08
Nodes (49): record_audit(), create_agent_key(), _get_org_agent(), list_agent_keys(), list_agents(), register_agent(), revoke_agent(), revoke_agent_key() (+41 more)

### Community 2 - "ts_js.py"
Cohesion: 0.08
Nodes (35): _build_languages(), _extract_from_declaration(), _add(), _first_line(), _node_text(), parse_ts_js_snapshot(), ParsedEdge, ParsedEntity (+27 more)

### Community 3 - "context/service.py"
Cohesion: 0.11
Nodes (28): get_context(), list_contexts(), _load_repo_for_actor(), publish_context(), retrieve_context(), verify_context(), assert_no_secrets(), compute_baseline_freshness() (+20 more)

### Community 4 - "app/main.py"
Cohesion: 0.06
Nodes (23): check_database(), dispose_engine(), configure_logging(), _redact(), _RedactingJsonFormatter, configure_telemetry(), instrument_fastapi(), create_app() (+15 more)

### Community 5 - "package.json"
Cohesion: 0.06
Nodes (44): nextConfig, dependencies, next@^15.3.0, react@^19.1.0, react-dom@^19.1.0, devDependencies, postcss@^8.5.0, tailwindcss@^4.1.0 (+36 more)

### Community 6 - "workers/main.py"
Cohesion: 0.09
Nodes (25): claim_next_job(), compute_backoff_seconds(), enqueue_indexing_job(), mark_job_failed(), mark_job_succeeded(), _utcnow(), build_app_jwt(), GitHubAppClient (+17 more)

### Community 7 - "backend"
Cohesion: 0.06
Nodes (36): defaults, env, runs-on, services, steps, run, DATABASE_URL, ENV (+28 more)

### Community 8 - "v1/checkpoints.py"
Cohesion: 0.19
Nodes (13): create_checkpoint(), latest_checkpoint(), _load_repo(), recover_checkpoint(), get_latest_checkpoint(), recover_checkpoint_summary(), CheckpointCreate, CheckpointRecoverRequest (+5 more)

### Community 9 - "v1/auth.py"
Cohesion: 0.19
Nodes (10): _exchange_github_code(), _fetch_github_profile(), get_me(), github_oauth_callback(), github_oauth_start(), logout(), _utcnow(), ActorResponse (+2 more)

### Community 10 - "server.py"
Cohesion: 0.11
Nodes (3): build_streamable_http_app(), _default_base_url(), _McpBearerAuthMiddleware

### Community 11 - "security.py"
Cohesion: 0.17
Nodes (10): generate_agent_api_key(), generate_session_token(), hash_token(), sign_oauth_state(), _state_serializer(), verify_oauth_state(), verify_token_hash(), payload_digest() (+2 more)

### Community 12 - "get_settings"
Cohesion: 0.17
Nodes (8): get_settings(), get_db(), get_engine(), get_session_factory(), _main(), auth_cookie(), test_mcp_mount_requires_agent_bearer_key(), test_mcp_tool_catalog_and_end_to_end_dispatch()

### Community 13 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 14 - "env.py"
Cohesion: 0.14
Nodes (6): do_run_migrations(), run_async_migrations(), run_migrations_online(), _json(), _ts_cols(), upgrade()

### Community 15 - "Phase 1 Context — Foundation & Contracts"
Cohesion: 0.12
Nodes (15): Baseline Endpoints & Modules in Phase 1, Environment Constraints Detected (30 Dec 2026), Explicitly Out of Scope for Phase 1 (Redirected), Initial Database Schema Scope (Alembic Baseline), Locked Decisions (Inherited from Stage 0 — `PROJECT.md`), Locked Phase 1 Implementation Decisions, Phase 1 Context — Foundation & Contracts, Phase Goal (+7 more)

### Community 16 - "Technical Requirements Document (TRD)"
Cohesion: 0.12
Nodes (16): 10.1 Checkpoint schema, 10.2 Recovery algorithm, 10. Checkpoint and Recovery Design, 15.1 Metrics, 15.2 OpenTelemetry and Langfuse, 15. Observability and Analytics, 1.1 Core technology choices, 1. Technical Summary (+8 more)

### Community 17 - "Phase 2 Context — GitHub & TS/JS Indexing"
Cohesion: 0.13
Nodes (13): API & Contract Additions in Phase 2, Explicitly Out of Scope for Phase 2 (Redirected), Locked Phase 2 Implementation Decisions, New Dependencies (Pinned via `uv.lock`), Phase 2 Context — GitHub & TS/JS Indexing, Phase Goal, Verification Criteria for Phase 2 Complete, Phase 2 Plan — GitHub & TS/JS Indexing (+5 more)

### Community 18 - "Phase 3 Context — Shared Context, Checkpoints & MCP"
Cohesion: 0.13
Nodes (13): Explicitly Out of Scope for Phase 3 (Redirected), Locked Phase 3 Implementation Decisions, New Dependencies, Phase 3 Context — Shared Context, Checkpoints & MCP, Phase Goal, Verification Criteria for Phase 3 Complete, Phase 3 Plan — Shared Context, Checkpoints & MCP, Wave 1 — Deps & Inspection (+5 more)

### Community 19 - "Phase Details"
Cohesion: 0.14
Nodes (13): Explicitly Deferred (Post-v1 / YAGNI), Overview, Phase 1: Foundation & Contracts, Phase 2: GitHub & TS/JS Indexing, Phase 3: Shared Context, Checkpoints & MCP, Phase 5: Context Optimization & Evals, Phase 6: Visual Intelligence & Analytics, Phase 7: Hardening & Production v1 (+5 more)

### Community 20 - "deps.py"
Cohesion: 0.29
Nodes (6): _actor_from_api_key(), _actor_from_session_cookie(), get_current_actor(), _is_expired(), _utcnow(), parse_agent_api_key_prefix()

### Community 21 - "8. Agent Integrations & APIs (`FR-080`–`FR-086`)"
Cohesion: 0.45
Nodes (13): get_agent_activity(), get_dependency_context(), get_repository_overview(), _request(), retrieve_project_context(), save_context(), search_code_symbols(), Tools (+5 more)

### Community 22 - "Implementation Decisions"
Cohesion: 0.15
Nodes (12): Canonical References, Deferred Ideas, GitHub PR Webhooks & Branch Isolation, Implementation Decisions, Incremental Sync & AST Diffing, Multi-User / Multi-Agent (`N` × `M`) MVP Gate E2E Proof, Phase 4: Sync, Invalidation & Impact - Context, Phase Boundary (+4 more)

### Community 23 - "Product Requirements Document (PRD)"
Cohesion: 0.15
Nodes (13): 11. Product Analytics and Evaluation, 12. Security, Privacy and Governance, 13. Risks and Mitigations, 15. Open Product Decisions, 16. Definition of Done, 1. Executive Summary, 3. Problem Statement, 4.1 Product goals (+5 more)

### Community 24 - "StatusBanner.tsx"
Cohesion: 0.29
Nodes (5): AuthService, AuthState, SessionUser, StatusBanner(), formatLabel()

### Community 25 - "README.md"
Cohesion: 0.18
Nodes (6): Event Contracts, GitHub Webhook Intake (`POST /api/v1/webhooks/github`), Indexing Job (`indexing_jobs`), Key Security Boundaries, MACCS Architecture (Phase 1 Baseline), Runtime Components

### Community 26 - "test_security_and_config.py"
Cohesion: 0.38
Nodes (5): Settings, assert_seed_allowed(), test_production_refuses_dev_seed(), test_production_requires_strong_secret_and_secure_cookie(), test_seed_guard_refuses_without_opt_in_and_in_prod()

### Community 27 - "build_mcp_server"
Cohesion: 0.22
Nodes (5): build_mcp_server(), recover_checkpoint(), repo_overview_resource(), save_checkpoint(), main()

### Community 28 - "test_auth_and_health.py"
Cohesion: 0.31
Nodes (6): test_github_oauth_callback_provisions_user_org_cookie_and_logout_revokes(), test_github_oauth_callback_rejects_invalid_state(), test_github_oauth_start_redirects_with_signed_state(), test_healthz_returns_ok_and_request_id(), test_readyz_returns_ready(), test_unauthenticated_me_returns_401()

### Community 29 - "MACCS Requirements"
Cohesion: 0.20
Nodes (9): 1. Identity, Organizations & Access (`FR-001`–`FR-007`), 2. Repository Indexing & Code Intelligence (`FR-010`–`FR-019`), 3. Shared Context & Knowledge Records (`FR-020`–`FR-027`), 4. Persistent Memory & Checkpoints (`FR-030`–`FR-036`), 5. Synchronization & Change Impact (`FR-040`–`FR-048`), 6. Retrieval & Token Optimization (`FR-050`–`FR-060`), 7. Dashboard & Visual Intelligence (`FR-070`–`FR-077`), 9. Non-Functional & Security Requirements (+1 more)

### Community 30 - "frontend"
Cohesion: 0.22
Nodes (9): NEXT_PUBLIC_API_URL, command, depends_on, environment, image, ports, volumes, working_dir (+1 more)

### Community 31 - "Phase 4: Sync, Invalidation & Impact - Discussion Log"
Cohesion: 0.22
Nodes (8): Deferred Ideas, GitHub PR Webhooks & Branch Isolation, Impact Graph & Freshness Rules, Incremental Sync Engine, MVP Gate E2E Harness & GSD Graphify / Planning Setup, Phase 4: Sync, Invalidation & Impact - Discussion Log, the agent's Discretion, Warning Delivery, Multi-Actor Ack Model & UI Surface

### Community 32 - "7. Functional Requirements"
Cohesion: 0.22
Nodes (9): 7.1 Identity, organizations and repository access, 7.2 Repository indexing and code intelligence, 7.3 Shared context and knowledge records, 7.4 Persistent memory and checkpoints, 7.5 Synchronization and change impact, 7.6 Intelligent retrieval and token optimization, 7.7 Graphical dashboard and analytics, 7.8 Agent integrations and APIs (+1 more)

### Community 33 - "acknowledge_impact_warning"
Cohesion: 0.50
Nodes (8): acknowledge_impact_warning(), analyze_change_impact(), check_context_freshness(), Minor Notes / Risks, Contracts, Integration Points, Warnings, Multi-Actor Acknowledgement & UI Surface, Phase 4: Sync, Invalidation & Impact

### Community 34 - "api"
Cohesion: 0.25
Nodes (8): command, depends_on, ports, volumes, postgres, condition, api, depends_on

### Community 35 - "postgres"
Cohesion: 0.25
Nodes (8): POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, environment, image, ports, volumes, postgres

### Community 36 - "MACCS — Shared Context Intelligence (SCI)"
Cohesion: 0.25
Nodes (7): Architecture Principles, Confirmed Stage 0 Decisions (Locked 30 Dec 2026), Core Tech Baseline, MACCS — Shared Context Intelligence (SCI), Non-Goals (MVP & Initial Release), Open Decisions (Deferred Beyond Phase 1), Overview

### Community 37 - "20. Implementation Sequence"
Cohesion: 0.25
Nodes (8): 20. Implementation Sequence, Phase 1 --- Foundation, Phase 2 --- Repository indexing, Phase 3 --- Shared context and checkpoints, Phase 4 --- Synchronization and impact, Phase 5 --- Context optimization, Phase 6 --- Dashboard, Phase 7 --- Production hardening

### Community 38 - "8. Token and Context Optimization"
Cohesion: 0.25
Nodes (8): 8.1 Optimization stages, 8.2 Token estimation, 8.3 Budget allocation, 8.4 Compression requirements, 8.5 Deduplication, 8.6 Delta retrieval and caching, 8.7 Evaluation, 8. Token and Context Optimization

### Community 39 - "worker"
Cohesion: 0.33
Nodes (7): build, context, dockerfile, worker, build, command, volumes

### Community 40 - "6. Core User Journeys"
Cohesion: 0.29
Nodes (7): 6.1 Connect a repository, 6.2 Register an agent and retrieve context, 6.3 Save and recover a checkpoint, 6.4 Cross-agent change propagation, 6.5 Token-optimized retrieval, 6.6 Explore the repository graph, 6. Core User Journeys

### Community 41 - "Phase 1 Verification — Foundation & Contracts"
Cohesion: 0.33
Nodes (5): Checks Executed, Minor Shortcuts / Deferrals Noted, Not Executed Locally (Known Host Gap), Phase 1 Verification — Foundation & Contracts, Verified Dependency Baseline (`backend/uv.lock`)

### Community 42 - "14. Release Plan"
Cohesion: 0.33
Nodes (6): 14. Release Plan, Release 0: Foundation, Release 1: Shared context MVP, Release 2: Synchronization and impact, Release 3: Context optimization, Release 4: Visual intelligence and production hardening

### Community 43 - "5. Users and Personas"
Cohesion: 0.33
Nodes (6): 5. Users and Personas, Persona A: Developer working with an AI agent, Persona B: Developer collaborating on the same repository, Persona C: Team lead / technical lead, Persona D: Platform administrator, Persona E: AI agent / IDE integration

### Community 44 - "5. Domain Model and Data Architecture"
Cohesion: 0.33
Nodes (6): 5.1 Tenant and identity model, 5.2 Repository model, 5.3 Context record, 5.4 Truth and provenance rules, 5.5 Dependency graph model, 5. Domain Model and Data Architecture

### Community 45 - "environment"
Cohesion: 0.50
Nodes (5): environment, COOKIE_SECURE, DATABASE_URL, ENV, environment

### Community 46 - "healthcheck"
Cohesion: 0.40
Nodes (5): interval, retries, test, timeout, healthcheck

### Community 47 - "MACCS Project State"
Cohesion: 0.40
Nodes (4): Locked Decisions, MACCS Project State, Next Action, Progress

### Community 48 - "10. Success Metrics"
Cohesion: 0.40
Nodes (5): 10.1 Functional quality, 10.2 Efficiency, 10.3 Quality guardrails, 10.4 Initial acceptance targets, 10. Success Metrics

### Community 49 - "11. API Design"
Cohesion: 0.40
Nodes (5): 11.1 Core REST endpoints, 11.2 Example context retrieval request, 11.3 Example response, 11.4 API contract rules, 11. API Design

### Community 50 - "14. Frontend and Graph Visualization"
Cohesion: 0.40
Nodes (5): 14.1 Dashboard pages, 14.2 Graph data contract, 14.3 Visual states, 14.4 Graph performance, 14. Frontend and Graph Visualization

### Community 51 - "16. Security Architecture"
Cohesion: 0.40
Nodes (5): 16.1 Authentication, 16.2 Authorization, 16.3 Data protection, 16.4 Prompt injection and untrusted content, 16. Security Architecture

### Community 52 - "17. Reliability and Scalability"
Cohesion: 0.40
Nodes (5): 17.1 Job processing, 17.2 Idempotency, 17.3 Failure handling, 17.4 Scaling path, 17. Reliability and Scalability

### Community 53 - "18. Testing Strategy"
Cohesion: 0.40
Nodes (5): 18.1 Unit tests, 18.2 Integration tests, 18.3 End-to-end tests, 18.4 Evaluation datasets, 18. Testing Strategy

### Community 54 - "7. Context Lifecycle"
Cohesion: 0.40
Nodes (5): 7.1 Context creation, 7.2 Context retrieval, 7.3 Ranking model, 7.4 Context package format, 7. Context Lifecycle

### Community 55 - "9. Change Impact and Freshness Engine"
Cohesion: 0.40
Nodes (5): 9.1 Change detection, 9.2 Impact process, 9.3 Freshness rules, 9.4 Conflict handling, 9. Change Impact and Freshness Engine

### Community 57 - "compilerOptions"
Cohesion: 0.50
Nodes (3): compilerOptions, baseUrl, paths

### Community 58 - "MCP Contracts"
Cohesion: 0.50
Nodes (3): MCP Contracts, Resources, Transports (Phase 3)

### Community 59 - "services"
Cohesion: 0.50
Nodes (3): services, volumes, maccs_pgdata

### Community 60 - "env_file"
Cohesion: 0.67
Nodes (4): env_file, path, required, env_file

### Community 61 - "MACCS — Shared Context Intelligence (SCI)"
Cohesion: 0.50
Nodes (4): Collaborator / Agent Quickstart, Docs & Contracts, MACCS — Shared Context Intelligence (SCI), Status (Phases 1–3 Complete)

### Community 62 - "2. Product Vision and Positioning"
Cohesion: 0.50
Nodes (4): 2.1 Vision, 2.2 Positioning, 2.3 Value propositions, 2. Product Vision and Positioning

### Community 63 - "8. MVP Scope"
Cohesion: 0.50
Nodes (4): 8. MVP Scope, Deferred beyond MVP, Included in MVP, MVP proof scenario

### Community 64 - "19. Team Development and Integration Contracts"
Cohesion: 0.50
Nodes (4): 19. Team Development and Integration Contracts, Initial contract ownership, Mandatory collaboration rules, Suggested ownership

### Community 65 - "21. Environment and Deployment"
Cohesion: 0.50
Nodes (4): 21.1 Local development services, 21.2 Configuration, 21.3 Backup and recovery, 21. Environment and Deployment

### Community 66 - "6. Indexing Pipeline"
Cohesion: 0.50
Nodes (4): 6.1 Initial indexing, 6.2 Incremental indexing, 6.3 Parsing and coverage, 6. Indexing Pipeline

### Community 67 - "12. MCP Server Design"
Cohesion: 0.67
Nodes (3): 12.2 MCP resources, 12.3 MCP security, 12. MCP Server Design

### Community 68 - "13. Git Provider Integration"
Cohesion: 0.67
Nodes (3): 13.1 Initial integration, 13.2 Webhook processing, 13. Git Provider Integration

## Knowledge Gaps
- **1 isolated node(s):** `maccs-backend`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 445 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ActorContext` connect `ActorContext` to `Repository`, `context/service.py`, `v1/checkpoints.py`, `v1/auth.py`, `deps.py`, `README.md`?**
  _High betweenness centrality (0.108) - this node is a cross-community bridge._
- **Are the 44 inferred relationships involving `ActorContext` (e.g. with `get_current_actor()` and `record_audit()`) actually correct?**
  _`ActorContext` has 44 INFERRED edges - model-reasoned connections that need verification._
- **What connects `maccs-backend` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Repository` be split into smaller, more focused modules?**
  _Cohesion score 0.08302808302808302 - nodes in this community are weakly interconnected._
- **Why does `Technical Requirements Document (TRD)` connect `Technical Requirements Document (TRD)` to `README.md`, `20. Implementation Sequence`, `8. Token and Context Optimization`, `5. Domain Model and Data Architecture`, `11. API Design`, `14. Frontend and Graph Visualization`, `16. Security Architecture`, `17. Reliability and Scalability`, `18. Testing Strategy`, `7. Context Lifecycle`, `9. Change Impact and Freshness Engine`, `19. Team Development and Integration Contracts`, `21. Environment and Deployment`, `6. Indexing Pipeline`, `12. MCP Server Design`, `13. Git Provider Integration`?**
  _High betweenness centrality (0.106) - this node is a cross-community bridge._
- **Are the 22 inferred relationships involving `Repository` (e.g. with `_validate_repo_ids_belong_to_org()` and `_load_repo()`) actually correct?**
  _`Repository` has 22 INFERRED edges - model-reasoned connections that need verification._
- **Should `ActorContext` be split into smaller, more focused modules?**
  _Cohesion score 0.08204245553643144 - nodes in this community are weakly interconnected._