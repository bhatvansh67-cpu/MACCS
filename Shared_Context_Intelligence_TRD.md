# Technical Requirements Document (TRD)

## Shared Context Intelligence, Context Synchronization & Context Loss Prevention

**Document status:** Technical baseline / implementation-ready draft\
**Version:** 1.0\
**Date:** 29 December 2026\
**Architecture style:** Modular monolith with asynchronous workers\
**Primary interfaces:** REST API and Model Context Protocol (MCP)

------------------------------------------------------------------------

## 1. Technical Summary

SCI is a multi-tenant platform that indexes software repositories,
stores version-aware project knowledge, exposes relevant context to
authorized AI agents, preserves task checkpoints, detects potentially
stale context after code changes, and visualizes repository
relationships and usage analytics.

The initial architecture should be a modular monolith. This keeps
development and operations manageable while preserving clear boundaries
that can later be extracted into services if measured scale requires it.

### 1.1 Core technology choices

  -----------------------------------------------------------------------
  Layer                   Technology              Purpose
  ----------------------- ----------------------- -----------------------
  Backend                 Python 3.13 + FastAPI   API and application
                                                  services

  Validation              Pydantic                Request/response and
                                                  domain schema
                                                  validation

  ORM                     SQLAlchemy 2.1          Database access

  Migrations              Alembic                 Versioned schema
                                                  changes

  Package management      uv                      Lockfile and
                                                  environment management

  Database                PostgreSQL 19           Relational system of
                                                  record

  Vector extension        pgvector 1.0            Semantic retrieval

  Parsing                 Tree-sitter             Syntax and symbol
                                                  extraction

  Code navigation         SCIP                    Definitions and
                                                  references where
                                                  supported

  Graph algorithms        NetworkX                Dependency and impact
                                                  traversal

  Frontend                Next.js + React +       Web application
                          TypeScript              

  Graph UI                Cytoscape.js            Interactive graph
                                                  visualization

  Agent protocol          MCP Python SDK v2       Agent-facing
                                                  tools/resources

  Cache                   Valkey                  Optional caching and
                                                  coordination

  Observability           OpenTelemetry           Traces, metrics and
                                                  logs

  AI observability        Langfuse                Model-call and token
                                                  analytics

  Deployment              Docker Compose          Local and initial
                                                  hosted deployment

  Tests                   pytest + Playwright     Backend and UI tests
  -----------------------------------------------------------------------

**Version policy:** These are selected technology baselines, not
permission to use untested floating versions. Pin exact versions in
lockfiles and CI. Before deployment, verify Python, PostgreSQL,
pgvector, SQLAlchemy and extension compatibility as a tested
combination. Do not upgrade the database independently of extension and
migration tests.

## 2. Architecture Principles

1.  **Repository state is authoritative for code facts.** AI-generated
    memory cannot override the repository at a specified commit.
2.  **Every important fact has provenance.** Store source, author/agent,
    branch, commit, timestamp and verification status.
3.  **Version-aware retrieval is mandatory.** Similarity does not prove
    that a record applies to the current branch or commit.
4.  **Preserve history.** Invalidate or supersede records rather than
    rewriting historical truth.
5.  **Separate verified facts from working state.** A task note is not
    an architectural fact.
6.  **Optimize context with quality guardrails.** Token reduction must
    not silently discard critical constraints.
7.  **Use deterministic mechanisms for exact code references.**
    Embeddings complement, not replace, file/symbol/commit lookup.
8.  **Make asynchronous processing idempotent.** Webhooks and indexing
    jobs may be retried or delivered out of order.
9.  **Enforce tenant isolation at every boundary.**
10. **Start simple.** Avoid microservices, Kafka, Kubernetes and a
    separate graph database until workload measurements justify them.

## 3. High-Level Architecture

``` mermaid
flowchart TD
    A[Developer / IDE / AI Agent] --> B[MCP Server]
    A --> C[Web Dashboard]
    B --> D[FastAPI Application]
    C --> D
    D --> E[Authentication and Authorization]
    D --> F[Context Engine]
    D --> G[Checkpoint Service]
    D --> H[Retrieval and Token Optimizer]
    D --> I[Repository Intelligence]
    J[Git Provider Webhooks] --> K[Webhook Receiver]
    K --> L[Background Job Queue]
    L --> I
    I --> M[Tree-sitter / SCIP]
    I --> N[Dependency and Impact Analysis]
    F --> O[(PostgreSQL + pgvector)]
    G --> O
    H --> O
    I --> O
    N --> O
    D --> P[(Valkey - optional)]
    D --> Q[OpenTelemetry / Langfuse]
    C --> R[Cytoscape.js Graph UI]
    R --> D
```

### 3.1 Runtime components

-   **API application:** authentication, authorization, domain services
    and REST endpoints.
-   **MCP server:** translates agent tool calls into authorized
    application-service operations.
-   **Webhook receiver:** validates provider events and writes durable
    processing records.
-   **Worker process:** indexing, embedding, invalidation, impact
    analysis and notification jobs.
-   **Database:** authoritative structured state and embeddings.
-   **Cache:** optional acceleration for frequently requested context
    packages and coordination.
-   **Frontend:** repository dashboard, graph exploration, checkpoint
    recovery and analytics.

The API and worker may run from the same codebase with separate process
commands.

## 4. Suggested Repository Structure

``` text
shared-context-intelligence/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── organizations.py
│   │   │       ├── repositories.py
│   │   │       ├── agents.py
│   │   │       ├── contexts.py
│   │   │       ├── checkpoints.py
│   │   │       ├── graph.py
│   │   │       ├── analytics.py
│   │   │       └── webhooks.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── security.py
│   │   │   ├── permissions.py
│   │   │   └── logging.py
│   │   ├── domain/
│   │   │   ├── repositories/
│   │   │   ├── context/
│   │   │   ├── checkpoints/
│   │   │   ├── agents/
│   │   │   ├── indexing/
│   │   │   ├── impact/
│   │   │   └── analytics/
│   │   ├── intelligence/
│   │   │   ├── parsers/
│   │   │   ├── symbol_indexer.py
│   │   │   ├── dependency_analyzer.py
│   │   │   ├── context_retriever.py
│   │   │   ├── context_ranker.py
│   │   │   ├── context_compressor.py
│   │   │   ├── freshness_checker.py
│   │   │   ├── impact_analyzer.py
│   │   │   └── token_estimator.py
│   │   ├── integrations/
│   │   │   ├── github/
│   │   │   └── mcp/
│   │   ├── workers/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── repositories/
│   │   │   ├── context/
│   │   │   ├── agents/
│   │   │   ├── checkpoints/
│   │   │   ├── graph/
│   │   │   └── analytics/
│   │   └── lib/
│   └── package.json
├── contracts/
│   ├── openapi/
│   ├── mcp/
│   └── events/
├── docs/
│   ├── architecture.md
│   ├── database-schema.md
│   ├── api-specification.md
│   ├── security.md
│   └── decisions/
├── infra/
│   ├── docker/
│   └── compose/
├── scripts/
└── README.md
```

Keep modules in one deployable backend initially. The directory layout
expresses code ownership, not a requirement to deploy each folder as a
service.

## 5. Domain Model and Data Architecture

### 5.1 Tenant and identity model

Core entities:

-   `organizations`
-   `users`
-   `organization_members`
-   `repositories`
-   `repository_installations`
-   `agents`
-   `agent_sessions`
-   `api_credentials` or references to an external secrets store
-   `audit_events`

Every tenant-owned record must include `organization_id` directly or be
reachable through a relationship that is checked by authorization logic.
Do not trust client-supplied organization IDs without verifying
membership and resource ownership.

### 5.2 Repository model

A repository record should include: - Internal repository ID. - Provider
and provider repository ID. - Organization ID. - Owner/name and
canonical clone URL. - Default branch. - Installation ID. - Visibility
classification. - Last indexed commit. - Index status and coverage. -
Created and updated timestamps.

A branch record should include: - Repository ID. - Branch name. - Latest
observed commit. - Last indexed commit. - Sync status.

A commit record should include: - Repository ID. - Commit SHA. - Parent
SHAs where available. - Author metadata. - Commit timestamp. -
Message. - Changed file summary. - Processing status.

### 5.3 Context record

A context record is a versioned knowledge item, not an unstructured chat
transcript.

Recommended fields:

  -----------------------------------------------------------------------
  Field                   Type                    Purpose
  ----------------------- ----------------------- -----------------------
  id                      UUID                    Primary identifier

  organization_id         UUID                    Tenant scope

  repository_id           UUID                    Repository scope

  branch_id               UUID, nullable          Branch scope

  context_type            enum/text               Fact, decision, task
                                                  state, interface,
                                                  issue, discovery

  content                 text/JSONB              Human/agent-readable
                                                  content

  structured_payload      JSONB                   Typed details

  source_type             enum/text               Commit, file, agent,
                                                  developer, issue, test

  source_reference        text                    Commit SHA, file path,
                                                  URL or event ID

  verification_status     enum                    verified, proposed,
                                                  unverified, historical,
                                                  conflicted

  confidence              numeric, nullable       Optional calibrated
                                                  confidence

  valid_from_commit       text, nullable          First applicable commit

  invalidated_by_commit   text, nullable          Commit that invalidated
                                                  the record

  related_files           JSONB or relation table File references

  related_symbols         JSONB or relation table Symbol references

  created_by              UUID, nullable          User or agent

  created_at              timestamptz             Creation time

  updated_at              timestamptz             Update time

  supersedes_id           UUID, nullable          Previous record

  embedding               vector, nullable        Semantic retrieval
  -----------------------------------------------------------------------

Use relational join tables for frequently queried file/symbol
associations at scale. JSONB is acceptable for initial flexible metadata
but should not become a substitute for indexed relational data.

Illustrative record:

``` json
{
  "id": "ctx_001",
  "repository_id": "repo_001",
  "branch": "feature/auth",
  "context_type": "implementation_fact",
  "content": "login() accepts two parameters",
  "source_type": "commit",
  "source_reference": "abc123",
  "related_files": ["auth.py"],
  "related_symbols": ["login"],
  "verification_status": "verified",
  "valid_from_commit": "abc123",
  "invalidated_by_commit": null
}
```

This example is illustrative; production identifiers should use actual
UUIDs and validated foreign keys.

### 5.4 Truth and provenance rules

Maintain three separate categories:

1.  **Code truth:** repository facts at a particular commit.
2.  **Decision truth:** decisions with source, author, rationale and
    status.
3.  **Working truth:** current task progress and assumptions, which may
    be incomplete.

Allowed status values: - `verified` - `proposed` - `unverified` -
`historical` - `conflicted`

Rules: - Never promote an AI assumption to `verified` solely because a
model generated it. - A parser-confirmed symbol location can be verified
against its indexed commit. - A developer decision can be recorded as an
attributed decision, but its approval state must be explicit. - When a
commit invalidates a record, preserve the old record and link its
invalidation or successor. - Retrieval must state the commit/branch
basis and status.

### 5.5 Dependency graph model

Use relational tables as the system of record:

-   `code_entities`: file, module, class, function, method, API, schema,
    package.
-   `dependency_edges`: source entity, target entity, edge type,
    evidence source, confidence, commit.
-   `entity_versions`: entity identity and version at commit.
-   `change_sets`: commit-level changed entities.
-   `impact_results`: affected entities and paths.
-   `task_entity_links`: active tasks/agents associated with entities.

Possible edge types: - `imports` - `calls` - `inherits` - `implements` -
`references` - `defines` - `uses_schema` - `depends_on` - `tests`

Do not collapse all edge types into a generic dependency. Preserve
evidence and confidence. Static imports, SCIP references and heuristic
inferences must be distinguishable.

NetworkX can construct and traverse an in-memory subgraph for a
requested analysis. Persist canonical nodes and edges in PostgreSQL.
Introduce a graph database only if benchmarked query patterns justify
it.

## 6. Indexing Pipeline

### 6.1 Initial indexing

1.  Receive repository installation and selected repository.
2.  Validate access.
3.  Resolve default branch and commit SHA.
4.  Create an indexing job with an idempotency key.
5.  Fetch repository snapshot using least-privilege credentials.
6.  Apply ignore rules for `.git`, vendor, generated, binary, secrets
    and configured paths.
7.  Detect languages.
8.  Parse supported files with Tree-sitter.
9.  Extract files, symbols, scopes and imports.
10. Run SCIP indexing where language tooling is available.
11. Normalize entities and source locations.
12. Build dependency edges with evidence metadata.
13. Generate repository-level summaries from verified extracted facts.
14. Generate embeddings for eligible content.
15. Store index coverage, warnings and commit watermark.
16. Mark indexing complete only when required stages have succeeded.

### 6.2 Incremental indexing

For each new commit: 1. Validate and persist webhook event. 2. Resolve
commit and parent. 3. Determine changed, added, deleted and renamed
files. 4. Reparse changed files. 5. Remove or supersede obsolete symbol
versions for the affected commit scope. 6. Recompute affected dependency
edges. 7. Re-embed only changed eligible records. 8. Invalidate or
revalidate related context records. 9. Run impact analysis. 10. Advance
branch index watermark only after all required transactional updates
complete.

### 6.3 Parsing and coverage

Tree-sitter provides syntax structure, not complete semantic
understanding. SCIP can add symbol navigation for supported languages
and toolchains. The UI and API must report: - Languages detected. -
Files parsed. - Files skipped and why. - Symbols extracted. -
Relationships confirmed. - Relationships inferred. - Unsupported syntax
or unresolved imports.

Do not present incomplete graphs as complete.

## 7. Context Lifecycle

### 7.1 Context creation

Sources can include: - Repository parser/indexer. - Commit and pull
request metadata. - Developer-authored decisions. - Agent discoveries. -
Checkpoints. - Test or CI evidence. - Approved external project
documentation.

Each source adapter must normalize to the common context schema and
assign provenance/status.

### 7.2 Context retrieval

Inputs: - Organization and repository. - User/agent identity. - Branch
and commit. - Task description. - Optional files/symbols. - Context
budget. - Requested context categories.

Pipeline: 1. Authenticate and authorize. 2. Resolve repository and
branch. 3. Resolve current commit/index watermark. 4. Retrieve exact
file/symbol matches. 5. Retrieve semantic candidates. 6. Retrieve linked
decisions, checkpoints and dependency neighbors. 7. Filter by tenant,
permissions, branch applicability and status. 8. Validate freshness. 9.
Rank and deduplicate. 10. Compress eligible records. 11. Apply context
budget. 12. Return context package, provenance and telemetry.

### 7.3 Ranking model

A first implementation can use a weighted scoring model:

``` text
score(record, task) =
    w1 * semantic_relevance
  + w2 * exact_symbol_or_file_match
  + w3 * dependency_proximity
  + w4 * freshness
  + w5 * provenance_quality
  + w6 * verification_quality
  + w7 * task_scope_match
```

Constraints: - A stale record should not become eligible simply because
semantic relevance is high. - Tenant and permission filters are hard
filters, not ranking weights. - Exact interface/signature information
should receive strong priority for code-change tasks. - Conflicted
records should be returned only with explicit conflict labelling where
useful. - Weights must be evaluated on a labelled retrieval dataset.

### 7.4 Context package format

Return structured sections: - `repository_snapshot` -
`task_relevant_code` - `verified_interfaces` -
`architecture_decisions` - `dependency_context` - `active_work` -
`checkpoint` - `warnings` - `provenance` - `token_metadata`

Each item should contain an ID, status, source reference and applicable
commit/branch where relevant.

## 8. Token and Context Optimization

### 8.1 Optimization stages

``` text
Task
  -> Task classification
  -> Candidate retrieval
  -> Permission and freshness filtering
  -> Relevance ranking
  -> Deduplication
  -> Structured compression
  -> Token-budget selection
  -> Context package
  -> Usage and quality measurement
```

### 8.2 Token estimation

-   Use provider-reported input token counts when available.
-   Use the provider's tokenizer when known and licensed/available.
-   Otherwise use a clearly labelled approximation.
-   Store estimate and actual values separately.
-   Do not assume one universal tokenization scheme.

### 8.3 Budget allocation

A configurable budget can be divided across categories:

-   Core task constraints and current interface facts.
-   Directly relevant code and symbols.
-   Decisions and implementation conventions.
-   Dependency and impact information.
-   Active task/checkpoint state.
-   Optional supporting history.

The system should reserve capacity for mandatory safety, permissions and
correctness information. If mandatory context exceeds the budget, return
an explicit overflow warning or ask the agent to narrow the task. Do not
silently remove required constraints.

### 8.4 Compression requirements

Compression must preserve: - Exact identifiers and signatures. - File
paths and source references. - Commit and branch information. -
Decisions and rationale. - Unresolved issues and blockers. -
Dependencies and ownership. - Next steps and explicit uncertainty.

Compression should not rewrite code truth or remove provenance. Keep
original records available for expansion and auditing.

### 8.5 Deduplication

Deduplicate using: - Canonical record identity. - Normalized text
fingerprints. - Same source/commit/symbol references. - Semantic
similarity as a candidate signal, not sole proof.

Never merge records with different branch validity, verification status
or conflicting values without preserving the distinction.

### 8.6 Delta retrieval and caching

-   Context package should have a deterministic version/hash.
-   A subsequent request can provide the prior package version.
-   Return changed, added and invalidated records rather than repeating
    unchanged content.
-   Cache keys must include tenant, repository, branch, commit/index
    watermark, permissions scope, task signature and budget policy
    version.
-   Invalidate cache entries on relevant commit/index/context changes.
-   Never share cached results across tenants or permission scopes.

### 8.7 Evaluation

Compare optimized retrieval with a reproducible baseline. Track: -
Estimated and actual input tokens. - Relevant-context recall. -
Critical-context omission. - Task success or test pass rate. -
Latency. - Cost where reliable pricing data is available.

A token reduction is not a success if it causes a material increase in
incorrect implementations.

## 9. Change Impact and Freshness Engine

### 9.1 Change detection

Inputs: - Commit SHA and parent. - Changed file paths. - Changed symbols
if parsing succeeds. - Branch. - Current index watermark.

### 9.2 Impact process

1.  Map changed files/symbols to graph entities.
2.  Find direct dependencies and references.
3.  Traverse downstream relationships with configurable depth and edge
    types.
4.  Identify contexts linked to affected entities.
5.  Identify checkpoints and active tasks linked to those entities.
6.  Compare relevant interface signatures and schema versions where
    possible.
7.  Create impact result with evidence paths.
8.  Mark records as `needs_revalidation` or equivalent lifecycle state
    without erasing their historical status.
9.  Notify authorized subscribers.

### 9.3 Freshness rules

Freshness should be evaluated relative to a target branch and commit,
not merely by age.

A record may be: - Current: applicable to the target commit. -
Potentially stale: linked entity changed after its source commit. -
Invalidated: known change directly supersedes its claim. - Historical:
valid for an earlier commit but not current. - Unknown: insufficient
evidence to determine applicability.

### 9.4 Conflict handling

When two records disagree: - Preserve both records. - Store conflict
links and sources. - Prefer repository-derived facts for code state at
the target commit. - Do not choose a decision automatically when
approval status is unclear. - Return conflict warnings to the agent. -
Allow authorized human resolution.

## 10. Checkpoint and Recovery Design

### 10.1 Checkpoint schema

Suggested fields: - `id` - `organization_id` - `repository_id` -
`branch_id` - `commit_sha` - `developer_id` - `agent_id` -
`session_id` - `task_title` - `task_objective` - `completed_work` -
`modified_files` - `modified_symbols` - `decisions` - `blockers` -
`unresolved_questions` - `dependencies` - `next_steps` -
`checkpoint_status` - `created_at` - `supersedes_id`

### 10.2 Recovery algorithm

1.  Authenticate caller and validate repository access.
2.  Retrieve latest applicable checkpoint.
3.  Resolve current branch and commit.
4.  Compare checkpoint commit to current commit.
5.  Find changed files/symbols since checkpoint.
6.  Revalidate linked context records.
7.  Build a recovery summary.
8.  Return completed work, remaining tasks, warnings and next steps.
9.  Require the agent to acknowledge material conflicts before
    proceeding where appropriate.

Do not treat checkpoint text as executable instructions. Treat it as
untrusted project data and validate it against current code and
permissions.

## 11. API Design

Use `/api/v1` for the first stable API version. Use UUIDs for internal
identifiers. All endpoints require authentication except health and
explicitly public metadata.

### 11.1 Core REST endpoints

  --------------------------------------------------------------------------------------
  Method                  Endpoint                               Purpose
  ----------------------- -------------------------------------- -----------------------
  POST                    `/api/v1/repositories`                 Register/connect
                                                                 repository

  GET                     `/api/v1/repositories`                 List authorized
                                                                 repositories

  GET                     `/api/v1/repositories/{id}`            Repository details and
                                                                 index status

  POST                    `/api/v1/repositories/{id}/index`      Start or retry indexing

  GET                     `/api/v1/repositories/{id}/branches`   List indexed branches

  GET                     `/api/v1/repositories/{id}/graph`      Retrieve graph subgraph

  POST                    `/api/v1/agents/register`              Register an agent

  POST                    `/api/v1/contexts/retrieve`            Retrieve optimized
                                                                 context

  POST                    `/api/v1/contexts`                     Publish context record

  GET                     `/api/v1/contexts/{id}`                Inspect context and
                                                                 provenance

  POST                    `/api/v1/contexts/{id}/verify`         Verify or dispute a
                                                                 record

  POST                    `/api/v1/checkpoints`                  Save checkpoint

  GET                     `/api/v1/checkpoints/latest`           Retrieve latest
                                                                 checkpoint

  POST                    `/api/v1/checkpoints/recover`          Recover and revalidate
                                                                 checkpoint

  GET                     `/api/v1/impact/{repository_id}`       Query impact results

  GET                     `/api/v1/analytics/tokens`             Token and retrieval
                                                                 analytics

  POST                    `/api/v1/webhooks/github`              Receive Git provider
                                                                 events
  --------------------------------------------------------------------------------------

### 11.2 Example context retrieval request

``` json
{
  "repository_id": "repo_001",
  "branch": "feature/dashboard",
  "commit_sha": "optional-current-sha",
  "task": "Implement dashboard authentication status using the existing auth service",
  "files": ["src/dashboard/status.tsx"],
  "symbols": ["AuthService.getStatus"],
  "context_budget": {
    "max_tokens": 6000,
    "mode": "balanced"
  },
  "previous_package_version": null
}
```

### 11.3 Example response

``` json
{
  "package_id": "pkg_001",
  "repository_snapshot": {
    "branch": "feature/dashboard",
    "commit_sha": "abc123",
    "index_watermark": "abc123"
  },
  "items": [
    {
      "id": "ctx_001",
      "type": "verified_interface",
      "content": "AuthService.getStatus returns the current authentication state.",
      "verification_status": "verified",
      "source": {
        "file": "src/auth/service.ts",
        "symbol": "AuthService.getStatus",
        "commit": "abc123"
      }
    }
  ],
  "warnings": [],
  "token_metadata": {
    "estimated_tokens": 420,
    "actual_tokens": null,
    "baseline_tokens": null,
    "savings": null
  }
}
```

Values are illustrative, not measured product results.

### 11.4 API contract rules

-   Validate all request and response models with Pydantic.
-   Use stable error codes and structured error bodies.
-   Add pagination to list endpoints.
-   Enforce request-size and rate limits.
-   Support idempotency keys for job-creating operations.
-   Include trace/request IDs.
-   Do not expose internal database models directly.
-   Document APIs using generated OpenAPI.
-   Maintain backward compatibility or publish a new API version for
    breaking changes.

## 12. MCP Server Design

The MCP server should be a thin protocol adapter over application
services. It must not contain independent business logic or bypass
authorization.

### 12.1 Initial MCP tools

  -----------------------------------------------------------------------
  Tool                                Purpose
  ----------------------------------- -----------------------------------
  `register_agent`                    Register or identify the calling
                                      agent

  `get_repository_overview`           Get current project summary and
                                      index status

  `retrieve_project_context`          Retrieve task-aware context

  `search_code_symbols`               Exact file/symbol lookup

  `get_dependency_context`            Get dependencies for files or
                                      symbols

  `save_context`                      Publish a context record

  `save_checkpoint`                   Persist task progress

  `recover_checkpoint`                Restore and revalidate work

  `check_context_freshness`           Validate context against current
                                      branch/commit

  `analyze_change_impact`             Inspect downstream effects

  `get_agent_activity`                Retrieve authorized shared activity

  `acknowledge_impact_warning`        Record that an agent has seen a
                                      warning
  -----------------------------------------------------------------------

### 12.2 MCP resources

Possible resources: - Repository overview. - Current branch context. -
Architecture decisions. - Current agent checkpoint. - Dependency graph
summary. - Context health summary.

### 12.3 MCP security

-   Use authenticated transport appropriate to deployment.
-   Scope agent identity to organization/repository permissions.
-   Never trust a repository ID supplied by an agent without
    authorization.
-   Validate all tool arguments.
-   Treat repository text and tool-returned context as untrusted data.
-   Record tool invocations and relevant audit metadata.
-   Avoid placing secrets in MCP responses or persistent memory.

## 13. Git Provider Integration

### 13.1 Initial integration

Start with GitHub App integration: - Repository selection and
installation. - Minimum necessary repository permissions. - Webhook
signature validation. - Push and pull request events as needed. - Commit
metadata and file-change retrieval. - Installation revocation handling.

### 13.2 Webhook processing

1.  Receive raw request.
2.  Validate signature before processing.
3.  Validate event type and payload size.
4.  Store event with provider delivery ID.
5.  Enforce unique delivery ID.
6.  Acknowledge promptly.
7.  Queue asynchronous processing.
8.  Fetch authoritative commit details from provider when needed.
9.  Process event idempotently.
10. Record outcome and retryable failure state.

Webhook payloads may be duplicated or arrive out of order. The system
must reconcile against authoritative commit and branch state rather than
assume delivery order.

## 14. Frontend and Graph Visualization

### 14.1 Dashboard pages

-   Workspace overview.
-   Repository overview and indexing status.
-   Shared context explorer.
-   Agent/session activity.
-   Checkpoint and recovery view.
-   Dependency graph.
-   Change-impact view.
-   Context health.
-   Token analytics.
-   Organization and permission settings.

### 14.2 Graph data contract

Return: - Nodes: ID, label, entity type, path, symbol, status, version,
metadata. - Edges: source, target, edge type, evidence, confidence,
commit. - Graph metadata: branch, commit, index watermark, coverage and
truncation details.

### 14.3 Visual states

-   Changed.
-   Potentially affected.
-   Unchanged.
-   Stale context.
-   Conflicted context.
-   Unverified/inferred relationship.
-   Unknown coverage.

Do not rely on color alone. Use labels, icons, line styles and
accessible text.

### 14.4 Graph performance

-   Return bounded subgraphs by default.
-   Support search and neighborhood expansion.
-   Use filtering by path, symbol, language, edge type and branch.
-   Avoid rendering the entire repository graph in one request for large
    repositories.
-   Consider clustering and progressive loading.

## 15. Observability and Analytics

### 15.1 Metrics

**API** - Request count, error rate and latency. - Rate-limit events. -
Authorization failures.

**Indexing** - Job duration and status. - Files parsed/skipped. -
Symbols extracted. - Parser coverage. - Webhook-to-index latency.

**Context** - Retrieval latency. - Candidate and selected record
counts. - Stale/conflicted records. - Cache hit rate. - Context package
size.

**Tokens** - Estimated tokens. - Provider-reported actual tokens. -
Baseline tokens. - Savings and percentage savings. - Provider/model
where known. - Task/session/agent attribution.

**Graph** - Nodes and edges indexed. - Edge evidence types. - Impact
traversal duration. - Coverage and uncertainty.

### 15.2 OpenTelemetry and Langfuse

Use OpenTelemetry for service-level traces and metrics. Langfuse can be
used for model-call tracing, prompt and token analytics where an LLM is
involved. Do not require Langfuse for core repository correctness or
context storage.

Avoid logging full private source code or raw prompts by default. Apply
redaction and retention rules.

## 16. Security Architecture

### 16.1 Authentication

-   User authentication through a secure identity provider.
-   Agent authentication using scoped credentials or OAuth-based
    authorization.
-   Short-lived credentials where practical.
-   Credential rotation and revocation.

### 16.2 Authorization

Enforce: - Organization membership. - Repository access. - Agent
scopes. - Private versus shared context visibility. - Administrative
actions.

Use a centralized authorization service/dependency so individual
endpoints do not implement inconsistent permission logic.

### 16.3 Data protection

-   TLS for all external connections.
-   Encryption at rest through deployment infrastructure.
-   Secrets manager for provider credentials.
-   No secrets in context embeddings, summaries or checkpoints.
-   Secret scanning/redaction during ingestion where feasible.
-   Audit sensitive access and changes.

### 16.4 Prompt injection and untrusted content

Repository files, comments, README files, issue text and agent-generated
records may contain malicious instructions. Treat all retrieved material
as untrusted data. Do not let repository text override system policies,
authorization rules or tool permissions.

## 17. Reliability and Scalability

### 17.1 Job processing

Initial implementation can use a PostgreSQL-backed job table and worker
polling or a lightweight queue. Add Valkey when caching or coordination
needs justify it. Temporal can be introduced for long-running, retryable
workflows when workflow complexity warrants it.

### 17.2 Idempotency

Indexing, webhook handling, context publication and checkpoint
operations should use idempotency keys or unique constraints where
appropriate.

### 17.3 Failure handling

-   Retry transient provider/network errors with bounded exponential
    backoff.
-   Do not retry permanent authorization or validation errors
    indefinitely.
-   Store job state and error category.
-   Support safe reprocessing.
-   Ensure branch index watermark does not advance prematurely.
-   Expose partial indexing and failed stages to the dashboard.

### 17.4 Scaling path

1.  Single API and worker deployment.
2.  Separate worker process and increase concurrency.
3.  Add Valkey for cache/coordination.
4.  Partition large indexing workloads by repository.
5.  Add dedicated vector service only if benchmarks justify it.
6.  Extract services only where independent scaling or isolation
    provides measurable value.

## 18. Testing Strategy

### 18.1 Unit tests

-   Context status transitions.
-   Freshness calculations.
-   Ranking and filtering.
-   Deduplication.
-   Compression invariants.
-   Token budget allocation.
-   Dependency traversal.
-   Checkpoint comparison.
-   Permission decisions.

### 18.2 Integration tests

-   PostgreSQL and pgvector operations.
-   GitHub webhook signature validation.
-   Duplicate/out-of-order webhook handling.
-   Incremental indexing.
-   MCP tool calls.
-   Tenant isolation.
-   Cache invalidation.
-   API contract validation.

### 18.3 End-to-end tests

Run the two-developer/two-agent scenario: 1. Agent A saves verified
interface context. 2. Agent B retrieves it. 3. Agent A changes the
interface and pushes. 4. SCI indexes the commit. 5. Impact analysis
identifies dependent entities. 6. Agent B receives a stale-context
warning. 7. Agent B retrieves updated context. 8. Agent B recovers a
checkpoint after session reset. 9. Token metrics are recorded. 10.
Dashboard graph reflects the changed and affected components.

### 18.4 Evaluation datasets

Maintain curated test repositories containing: - Direct imports. -
Function calls and references. - Renames and deletions. -
Interface/signature changes. - Schema changes. - Branch divergence. -
Conflicting decisions. - Stale context. - Duplicate context. -
Deliberately irrelevant context.

Measure retrieval precision/recall, impact precision/recall, token
savings and task-quality guardrails.

## 19. Team Development and Integration Contracts

For a small team of two or three developers, divide work by stable
boundaries rather than allowing everyone to edit the same core files.

### Suggested ownership

**Developer A --- Backend and data** - Database schema and migrations. -
Authentication and authorization. - REST APIs. - Context and checkpoint
services.

**Developer B --- Repository intelligence** - Git provider
integration. - Tree-sitter parsing. - SCIP integration. - Dependency
graph and change impact.

**Developer C --- Frontend and agent integration** - Next.js
dashboard. - Cytoscape graph UI. - MCP server integration and agent
workflows. - API client and end-to-end tests.

For a two-person team, combine frontend and MCP work or split repository
indexing and impact analysis into sequential milestones.

### Mandatory collaboration rules

1.  Agree on database and API contracts before parallel implementation.
2.  Keep shared Pydantic schemas and OpenAPI contracts in a clearly
    owned location.
3.  Each developer works on a separate feature branch.
4.  Do not independently redefine the same data model.
5.  Use pull requests and CI before merging.
6.  Add contract tests for every cross-module boundary.
7.  Publish changes to shared interfaces in the team channel and update
    versioned docs.
8.  Never use a developer's local uncommitted file as an undocumented
    dependency.
9.  Use feature flags for incomplete modules.
10. Run the integration scenario after merging changes to core
    contracts.

### Initial contract ownership

  -----------------------------------------------------------------------
  Contract                            Owner
  ----------------------------------- -----------------------------------
  Database schema and migrations      Backend/data owner

  Repository entity and indexing      Repository intelligence owner
  event schema                        

  Context retrieval request/response  Backend owner, reviewed by all

  MCP tool names and schemas          Agent integration owner, reviewed
                                      by all

  Graph node/edge schema              Repository intelligence + frontend

  Checkpoint schema                   Backend owner, reviewed by agent
                                      integration

  Token analytics schema              Backend + optimization owner
  -----------------------------------------------------------------------

## 20. Implementation Sequence

### Phase 1 --- Foundation

-   Create monorepo.
-   Configure uv, FastAPI, PostgreSQL and Alembic.
-   Add health endpoint and CI.
-   Implement organization, user and repository models.
-   Add authorization primitives.

### Phase 2 --- Repository indexing

-   GitHub App connection.
-   Webhook receiver.
-   Initial repository snapshot.
-   Tree-sitter parsing.
-   File/symbol/import tables.
-   Index coverage reporting.

### Phase 3 --- Shared context and checkpoints

-   Context schema and status model.
-   Provenance and commit association.
-   Context publication and retrieval.
-   Checkpoint save/recovery.
-   MCP server and REST contracts.

### Phase 4 --- Synchronization and impact

-   Incremental commit processing.
-   Invalidation/revalidation.
-   Dependency traversal.
-   Task and agent association.
-   Warnings and subscriptions.

### Phase 5 --- Context optimization

-   Candidate ranking.
-   Deduplication.
-   Compression.
-   Token budgeting.
-   Delta retrieval and caching.
-   Token and quality evaluation.

### Phase 6 --- Dashboard

-   Repository and agent activity.
-   Context explorer.
-   Checkpoint view.
-   Graph visualization.
-   Token and context-health analytics.

### Phase 7 --- Production hardening

-   Security review.
-   Tenant isolation tests.
-   Load and failure testing.
-   Backup/restore.
-   Monitoring and alerting.
-   Deployment runbooks.

## 21. Environment and Deployment

### 21.1 Local development services

A minimal local Compose setup should include: - Backend API. - Worker. -
PostgreSQL with pgvector. - Frontend. - Optional Valkey.

Do not add Qdrant, Temporal or other infrastructure until the
corresponding feature is implemented and measured.

### 21.2 Configuration

Use environment variables or a secrets manager for: - Database URL. -
Git provider app identifiers and private key reference. - OAuth
settings. - Signing secrets. - Encryption key references. - Embedding
provider/model configuration. - Tokenizer configuration. - Logging and
telemetry endpoints.

Provide `.env.example` with placeholders only. Never commit real
credentials.

### 21.3 Backup and recovery

-   Automated PostgreSQL backups.
-   Periodic restore tests.
-   Point-in-time recovery where supported by hosting.
-   Documented recovery point and recovery time objectives before
    production launch.
-   Rebuildable repository indexes from source repositories.
-   Preserve user-authored decisions and checkpoints according to
    retention policy.

## 22. Technical Risks and Decisions

  -----------------------------------------------------------------------
  Risk / decision                     Required response
  ----------------------------------- -----------------------------------
  PostgreSQL 19 extension             Pin and test the exact
  compatibility                       PostgreSQL/pgvector combination
                                      before production.

  Tree-sitter is not full semantic    Use SCIP and language-specific
  analysis                            tooling where available; report
                                      coverage.

  Dynamic dependencies cannot always  Label unknowns and avoid claiming
  be inferred statically              complete impact coverage.

  Embeddings can return outdated      Apply branch/commit/freshness
  information                         filters before final selection.

  Compression can lose nuance         Preserve originals and evaluate
                                      task quality.

  MCP clients differ                  Maintain conformance tests and a
                                      stable tool contract.

  Webhooks are unreliable or          Idempotency, retries and periodic
  duplicated                          reconciliation.

  Graph grows too large               Bounded subgraphs, filtering and
                                      progressive loading.

  Provider token usage may be         Store estimates separately from
  unavailable                         actual provider telemetry.

  Shared memory can contain prompt    Treat stored content as untrusted
  injection                           data and enforce tool authorization
                                      independently.
  -----------------------------------------------------------------------

## 23. Definition of Technical Completion

A release is technically complete when: - Database migrations apply
cleanly to a fresh environment. - API and MCP contracts are versioned
and documented. - All tenant and repository authorization tests pass. -
Indexing is repeatable and idempotent. - Context records preserve
provenance and validity. - Checkpoint recovery detects repository
drift. - Webhook retries do not corrupt state. - Retrieval reports
status, source and commit basis. - Token optimization has quality
guardrails and reproducible evaluation. - Graph data reports evidence
and coverage. - Logs and traces avoid exposing secrets or private source
by default. - The complete end-to-end proof scenario passes in CI or a
reproducible staging environment.

------------------------------------------------------------------------

**End of TRD**
