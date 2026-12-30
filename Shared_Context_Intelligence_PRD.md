# Product Requirements Document (PRD)

## Shared Context Intelligence, Context Synchronization & Context Loss Prevention

**Document status:** Product baseline / implementation-ready draft\
**Version:** 1.0\
**Date:** 29 December 2026\
**Product type:** Developer productivity platform / AI coding
infrastructure\
**Primary users:** Software development teams using multiple developers,
repositories, IDEs and AI coding agents

------------------------------------------------------------------------

## 1. Executive Summary

Shared Context Intelligence (SCI) is a repository-centric intelligence
and context-management platform for software teams working with AI
coding agents. It provides a persistent, version-aware shared knowledge
layer so developers and compatible agents can understand the current
state of a project, reuse verified knowledge, recover interrupted work,
detect potentially incompatible changes, and retrieve only the context
needed for a task.

The platform addresses a central problem in AI-assisted collaborative
development: each developer and agent often operates with a partial,
temporary or stale understanding of the same codebase. Knowledge is
fragmented across IDE sessions, prompts, chat histories, branches,
commits and individual developers. When one agent changes an interface,
another may continue implementing against an outdated assumption. When a
session ends, useful progress and reasoning can disappear. Repeatedly
loading large amounts of repository context also wastes tokens and
increases latency and cost.

SCI combines five capabilities:

1.  **Shared project intelligence:** structured, permission-aware
    project knowledge shared across developers and compatible agents.
2.  **Persistent memory and recovery:** checkpoints and resumable task
    state that survive session termination and context-window resets.
3.  **Version-aware synchronization:** commit- and branch-aware
    freshness validation, change propagation and stale-context warnings.
4.  **Context optimization:** task-aware retrieval, deduplication,
    compression, caching and token-budget management, measured against
    task quality.
5.  **Visual code intelligence:** interactive dependency, change-impact,
    context-health and token-usage visualizations.

SCI is not intended to replace Git, code review, issue tracking, IDEs or
AI coding agents. It is an intelligence and coordination layer that
connects them.

## 2. Product Vision and Positioning

### 2.1 Vision

Make project knowledge persistent, shared, explainable and efficient so
that multiple developers and AI agents can collaborate on a codebase
without losing important context or unknowingly working from
incompatible assumptions.

### 2.2 Positioning

**A Shared Intelligence and Context Optimization Layer for AI-Powered
Software Development.**

### 2.3 Value propositions

-   **Collective intelligence:** project knowledge can be reused across
    people, sessions and compatible agents.
-   **Context efficiency:** agents receive relevant, fresh context
    rather than repeatedly ingesting entire repositories or histories.
-   **Compatibility awareness:** changes are connected to affected
    files, symbols, tasks and agents.
-   **Continuity:** work can resume from structured checkpoints after
    interruptions.
-   **Visibility:** developers can inspect why a context item was
    retrieved, whether it is current and what a change may affect.

## 3. Problem Statement

Teams using multiple AI coding agents encounter recurring problems:

-   Each agent has an isolated conversation and incomplete project
    understanding.
-   Important architectural decisions and implementation reasoning are
    repeated or lost.
-   Agents may use stale function signatures, schemas, APIs or
    dependency assumptions.
-   Developers cannot easily see which active tasks depend on a changed
    component.
-   Context windows fill with duplicated or irrelevant repository
    material.
-   A session restart can discard task progress and next steps.
-   Vector similarity alone can retrieve semantically related but
    version-inaccurate information.
-   Teams lack a unified view of context health, synchronization and
    token efficiency.

These issues increase rework, integration failures, token costs and
development time.

## 4. Goals and Non-Goals

### 4.1 Product goals

1.  Enable multiple authorized developers to connect to the same
    repository.
2.  Expose shared project context to multiple compatible AI agents
    through stable interfaces.
3.  Preserve task progress and support reliable session recovery.
4.  Tie repository-derived facts to branches, commits, files and
    symbols.
5.  Detect and mark stale, conflicting, provisional and historical
    knowledge.
6.  Identify downstream impact when code changes.
7.  Optimize context retrieval while preserving correctness and critical
    information.
8.  Measure token usage, retrieval efficiency and quality.
9.  Provide useful interactive visualizations of code and context
    relationships.
10. Maintain tenant isolation, permission checks and auditable access.

### 4.2 Non-goals for the initial release

-   Replacing GitHub, GitLab, Jira, Linear or source-control workflows.
-   Automatically merging code or making unapproved code changes.
-   Guaranteeing that every semantic incompatibility can be detected.
-   Training a proprietary foundation model.
-   Storing every raw conversation indefinitely.
-   Replacing IDE-native context or agent memory in every environment.
-   Building a general-purpose enterprise knowledge-management platform.
-   Starting with a distributed microservice architecture or a dedicated
    graph database.
-   Supporting every programming language with equal semantic depth on
    day one.

## 5. Users and Personas

### Persona A: Developer working with an AI agent

Needs to start a task without manually explaining the whole repository,
see relevant decisions and interfaces, and resume work after an
interruption.

### Persona B: Developer collaborating on the same repository

Needs to know what teammates and their agents are changing, whether a
dependency has changed, and whether their implementation is now based on
stale information.

### Persona C: Team lead / technical lead

Needs visibility into architecture, active work, dependency impact,
unresolved conflicts, context health and team-wide AI usage.

### Persona D: Platform administrator

Needs to connect repositories, manage users and agent permissions,
configure retention, inspect audit records and enforce data isolation.

### Persona E: AI agent / IDE integration

Needs a provider-independent way to identify a repository and branch,
retrieve relevant context, publish discoveries, create checkpoints and
receive invalidation or impact information.

## 6. Core User Journeys

### 6.1 Connect a repository

1.  User signs in.
2.  User installs or authorizes the Git provider integration.
3.  User selects a repository and grants the minimum required
    permissions.
4.  SCI records repository identity and default branch.
5.  Initial indexing job is queued.
6.  Dashboard displays indexing progress and supported-language
    coverage.
7.  User can inspect the generated repository overview and indexing
    limitations.

**Acceptance:** repository access is scoped to the authorized
installation and tenant; indexing can be retried safely.

### 6.2 Register an agent and retrieve context

1.  An agent connects through MCP or the REST API.
2.  It identifies the user, organization, repository, branch and current
    commit when available.
3.  It submits a task description and optional file/symbol hints.
4.  SCI ranks relevant repository facts, decisions, checkpoints and
    dependencies.
5.  SCI checks freshness and permissions.
6.  SCI returns a bounded context package with source references,
    confidence/status and token estimate.
7.  The agent can report which context it used.

**Acceptance:** response is repository- and branch-aware; unverified or
stale items are clearly labelled and are not silently presented as
current facts.

### 6.3 Save and recover a checkpoint

1.  Agent or developer saves a checkpoint.
2.  SCI stores task objective, completed work, modified files/symbols,
    decisions, blockers, unresolved questions, dependencies and next
    steps.
3.  Session ends or context window resets.
4.  Agent requests recovery.
5.  SCI loads the checkpoint and compares its recorded commit with the
    current repository state.
6.  SCI flags changed or invalidated assumptions.
7.  SCI returns a concise continuation package.

**Acceptance:** recovery does not blindly replay stale instructions; it
reports the checkpoint's source commit and differences requiring review.

### 6.4 Cross-agent change propagation

1.  Agent A records work on a branch and pushes a commit.
2.  Git provider webhook notifies SCI.
3.  SCI identifies changed files and symbols and updates the index.
4.  Impact analysis traverses dependency relationships.
5.  SCI identifies active tasks or context records that refer to
    affected interfaces.
6.  SCI marks affected context as needing revalidation and notifies
    authorized subscribers.
7.  Agent B retrieves updated context before continuing.

**Acceptance:** notifications are traceable to a commit and affected
symbols; a warning is not represented as proof of a bug.

### 6.5 Token-optimized retrieval

1.  Agent submits a task and a context budget.
2.  SCI identifies candidate context.
3.  It filters by permissions, repository, branch, commit freshness and
    status.
4.  It ranks candidates by task relevance, dependency distance, recency,
    confidence and source quality.
5.  It removes duplicates and compresses suitable records.
6.  It selects content within a token budget, preserving required
    constraints and critical dependencies.
7.  It returns the context package and token/retrieval metadata.
8.  Later, evaluation compares token savings with task quality.

**Acceptance:** SCI never claims a token saving without a defined
baseline and measurement method; critical items may exceed a soft budget
or cause an explicit budget warning rather than being silently dropped.

### 6.6 Explore the repository graph

1.  User opens the repository graph.
2.  User filters by branch, language, file, symbol, developer, agent or
    change.
3.  User selects a node.
4.  SCI displays source location, definitions/references, dependency
    edges, commit history and related context records.
5.  User selects a commit or change set to see affected downstream
    nodes.

**Acceptance:** every graph edge has a known source and edge type;
inferred relationships are labelled separately from
parser/indexer-confirmed relationships.

## 7. Functional Requirements

Priority definitions: - **P0:** required for a usable MVP. - **P1:**
important for the first production-capable release. - **P2:** later
enhancement.

### 7.1 Identity, organizations and repository access

  ------------------------------------------------------------------------
  ID                      Requirement              Priority
  ----------------------- ------------------------ -----------------------
  FR-001                  Support user accounts    P0
                          and                      
                          organization/workspace   
                          membership.              

  FR-002                  Support repository       P0
                          connection through a Git 
                          provider integration.    

  FR-003                  Enforce repository-level P0
                          and organization-level   
                          permissions.             

  FR-004                  Record repository        P0
                          identity, provider,      
                          default branch and       
                          installation ownership.  

  FR-005                  Support revoking         P0
                          repository and agent     
                          access.                  

  FR-006                  Maintain audit records   P1
                          for sensitive            
                          operations.              

  FR-007                  Support configurable     P1
                          data retention and       
                          deletion workflows.      
  ------------------------------------------------------------------------

### 7.2 Repository indexing and code intelligence

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-010                  Index repository files  P0
                          at a specific commit.   

  FR-011                  Detect languages and    P0
                          exclude configured      
                          generated, vendor and   
                          binary paths.           

  FR-012                  Parse supported         P0
                          languages into files,   
                          symbols and syntax      
                          relationships.          

  FR-013                  Store stable source     P0
                          locations and symbol    
                          identifiers where       
                          available.              

  FR-014                  Extract imports and     P0
                          statically discoverable 
                          dependencies.           

  FR-015                  Store branch and commit P0
                          association for indexed 
                          facts.                  

  FR-016                  Re-index changed files  P0
                          incrementally.          

  FR-017                  Support symbol          P1
                          definitions and         
                          references through SCIP 
                          or equivalent indexes.  

  FR-018                  Track parsing coverage  P1
                          and unresolved          
                          relationships.          

  FR-019                  Support configurable    P2
                          language-specific       
                          analyzers.              
  -----------------------------------------------------------------------

### 7.3 Shared context and knowledge records

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-020                  Store structured        P0
                          context records with    
                          type, content, source   
                          and provenance.         

  FR-021                  Distinguish verified,   P0
                          proposed, unverified,   
                          historical and          
                          conflicted records.     

  FR-022                  Associate records with  P0
                          repository, branch,     
                          commit, files and       
                          symbols when            
                          applicable.             

  FR-023                  Store creator,          P0
                          timestamps, confidence  
                          and verification        
                          metadata.               

  FR-024                  Support shared          P1
                          repository context and  
                          scoped private          
                          developer/session       
                          context.                

  FR-025                  Preserve historical     P0
                          records and record      
                          invalidation rather     
                          than silently           
                          overwriting history.    

  FR-026                  Allow authorized users  P1
                          to correct, verify or   
                          dispute records.        

  FR-027                  Preserve decision       P1
                          rationale and rejected  
                          alternatives.           
  -----------------------------------------------------------------------

### 7.4 Persistent memory and checkpoints

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-030                  Create structured       P0
                          checkpoints for active  
                          tasks.                  

  FR-031                  Include completed work, P0
                          modified files/symbols, 
                          decisions, blockers and 
                          next steps.             

  FR-032                  Associate checkpoints   P0
                          with developer, agent,  
                          repository, branch and  
                          commit.                 

  FR-033                  Retrieve checkpoints    P0
                          after a new session     
                          starts.                 

  FR-034                  Compare checkpoint      P0
                          state with current      
                          repository state.       

  FR-035                  Mark affected           P0
                          checkpoint details as   
                          needing revalidation.   

  FR-036                  Support checkpoint      P1
                          history and             
                          supersession.           
  -----------------------------------------------------------------------

### 7.5 Synchronization and change impact

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-040                  Receive and verify Git  P0
                          provider webhook        
                          events.                 

  FR-041                  Process duplicate and   P0
                          out-of-order events     
                          idempotently.           

  FR-042                  Identify changed files  P0
                          and, where possible,    
                          changed symbols.        

  FR-043                  Update or invalidate    P0
                          context associated with 
                          changed code.           

  FR-044                  Traverse dependency     P1
                          relationships to        
                          estimate downstream     
                          impact.                 

  FR-045                  Identify active tasks   P1
                          and agents associated   
                          with impacted           
                          components.             

  FR-046                  Notify authorized       P1
                          subscribers of          
                          potentially stale       
                          context.                

  FR-047                  Support branch-specific P0
                          context without         
                          confusing it with the   
                          default branch.         

  FR-048                  Show synchronization    P1
                          status and last         
                          processed commit.       
  -----------------------------------------------------------------------

### 7.6 Intelligent retrieval and token optimization

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-050                  Retrieve context based  P0
                          on task description and 
                          repository state.       

  FR-051                  Support exact           P0
                          file/symbol lookup in   
                          addition to semantic    
                          retrieval.              

  FR-052                  Rank records using      P1
                          relevance, freshness,   
                          provenance, confidence  
                          and dependency          
                          proximity.              

  FR-053                  Deduplicate overlapping P1
                          context.                

  FR-054                  Compress suitable       P1
                          records while           
                          preserving structured   
                          fields and references.  

  FR-055                  Support incremental     P1
                          retrieval since a prior 
                          context version.        

  FR-056                  Enforce configurable    P1
                          context/token budgets.  

  FR-057                  Measure retrieved and   P1
                          estimated token counts  
                          by task, session, agent 
                          and provider.           

  FR-058                  Measure cache hits,     P1
                          latency and token       
                          savings against a       
                          defined baseline.       

  FR-059                  Track quality signals   P1
                          alongside token         
                          savings.                

  FR-060                  Explain why a context   P2
                          item was selected or    
                          excluded.               
  -----------------------------------------------------------------------

### 7.7 Graphical dashboard and analytics

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-070                  Show repository file    P1
                          and symbol dependency   
                          graphs.                 

  FR-071                  Show changed and        P1
                          potentially affected    
                          graph nodes.            

  FR-072                  Show context freshness  P1
                          and conflict status.    

  FR-073                  Show agent activity and P1
                          task-to-component       
                          associations.           

  FR-074                  Show token usage and    P1
                          retrieval analytics.    

  FR-075                  Show a timeline of      P2
                          commits, context        
                          changes and             
                          checkpoints.            

  FR-076                  Allow filtering and     P1
                          inspecting graph nodes  
                          and edges.              

  FR-077                  Display graph coverage  P1
                          and uncertainty.        
  -----------------------------------------------------------------------

### 7.8 Agent integrations and APIs

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-080                  Provide a versioned     P0
                          REST API.               

  FR-081                  Provide an MCP server   P0
                          with documented tools   
                          and resources.          

  FR-082                  Support agent           P0
                          registration and        
                          authentication.         

  FR-083                  Provide context         P0
                          retrieval, context      
                          publication and         
                          checkpoint operations.  

  FR-084                  Provide freshness and   P1
                          impact lookup           
                          operations.             

  FR-085                  Provide                 P1
                          webhook/subscription or 
                          polling mechanisms for  
                          updates.                

  FR-086                  Maintain compatibility  P0
                          and versioning policies 
                          for API and MCP         
                          contracts.              
  -----------------------------------------------------------------------

## 8. MVP Scope

The MVP should prove the core cross-agent workflow, not attempt to ship
every advanced feature.

### Included in MVP

-   One Git provider integration (GitHub first).
-   Multiple users and agents accessing one repository.
-   Repository metadata and initial file indexing.
-   Basic Tree-sitter parsing for selected languages.
-   File/import dependency graph.
-   Structured context records with provenance and status.
-   Checkpoint creation and recovery.
-   Commit/webhook-based change detection.
-   Basic stale-context invalidation.
-   Exact file/symbol retrieval and basic semantic retrieval.
-   MCP and REST interfaces.
-   Basic dashboard for repository, context and agent activity.
-   Tenant/repository authorization and audit basics.

### Deferred beyond MVP

-   Full interprocedural call graph for every language.
-   Advanced cross-branch semantic conflict detection.
-   Automatic code repair or merge.
-   Sophisticated compression models and adaptive budget policies.
-   Large-scale distributed event processing.
-   Dedicated graph database.
-   Full multi-provider cost accounting where provider telemetry is
    unavailable.
-   Advanced team analytics and enterprise policy controls.

### MVP proof scenario

Two developers use different compatible agents on one repository:

1.  Agent A retrieves and publishes verified context about an
    authentication interface.
2.  Agent B retrieves that context while implementing a dependent
    feature.
3.  Agent A changes the interface and pushes a commit.
4.  SCI detects the change, reindexes relevant files and identifies
    dependent components.
5.  Agent B's relevant context is marked for revalidation.
6.  Agent B retrieves updated context and continues.
7.  Agent B can recover its checkpoint after a session restart.
8.  Retrieval reports context size and token estimates.

The MVP is successful when this scenario works repeatedly and produces
traceable, inspectable results.

## 9. Non-Functional Requirements

  -----------------------------------------------------------------------
  ID                      Area                    Requirement
  ----------------------- ----------------------- -----------------------
  NFR-001                 Security                Enforce tenant and
                                                  repository isolation on
                                                  every data access path.

  NFR-002                 Security                Never store API keys,
                                                  passwords, private keys
                                                  or access tokens in
                                                  shared AI memory.

  NFR-003                 Security                Encrypt network traffic
                                                  and sensitive stored
                                                  data.

  NFR-004                 Security                Verify webhook
                                                  signatures and protect
                                                  against
                                                  replay/duplicate
                                                  events.

  NFR-005                 Reliability             Make indexing and
                                                  webhook processing
                                                  idempotent and
                                                  retryable.

  NFR-006                 Reliability             Preserve historical
                                                  context and checkpoint
                                                  records through
                                                  updates.

  NFR-007                 Performance             Use incremental
                                                  indexing rather than
                                                  full reindexing for
                                                  ordinary commits.

  NFR-008                 Performance             Return bounded context
                                                  packages with
                                                  configurable limits.

  NFR-009                 Observability           Expose structured logs,
                                                  metrics and distributed
                                                  traces.

  NFR-010                 Maintainability         Use modular boundaries
                                                  and versioned API
                                                  contracts.

  NFR-011                 Portability             Support Docker-based
                                                  development and
                                                  deployment.

  NFR-012                 Accessibility           Ensure dashboard
                                                  navigation and
                                                  essential status
                                                  information are
                                                  keyboard accessible.

  NFR-013                 Explainability          Expose source, commit,
                                                  status and rationale
                                                  for retrieved context.

  NFR-014                 Privacy                 Provide configurable
                                                  retention and deletion
                                                  controls.
  -----------------------------------------------------------------------

Initial performance targets should be treated as engineering objectives,
not guarantees, and validated using representative repositories:

-   Cached context retrieval: p95 under 500 ms for a modest repository
    and bounded request.
-   Standard context retrieval: p95 under 2 seconds, excluding external
    embedding/model latency.
-   Webhook acknowledgement: p95 under 1 second; expensive indexing runs
    asynchronously.
-   Incremental processing: only changed or impacted files should be
    reprocessed where possible.
-   Dashboard graph rendering: usable for an initial view of up to a few
    thousand visible nodes with filtering or progressive loading.
-   Availability target for early hosted beta: 99.5% monthly, excluding
    planned maintenance.

## 10. Success Metrics

### 10.1 Functional quality

-   Context retrieval precision and recall on a labelled evaluation set.
-   Stale-context detection precision and recall.
-   Checkpoint recovery completeness and correctness.
-   Dependency graph precision and coverage.
-   Change-impact precision and recall.
-   Percentage of agent sessions using shared context successfully.
-   Cross-agent integration failures attributable to stale context.

### 10.2 Efficiency

-   Tokens retrieved per task.
-   Token savings compared with a defined full-context baseline.
-   Cache hit rate.
-   Context retrieval latency.
-   Duplicate content removed.
-   Cost per task where provider usage and pricing data are available.

### 10.3 Quality guardrails

Token savings must not be evaluated alone. Track: - Task completion or
acceptance rate. - Test pass rate for evaluated coding tasks. -
Important-context omission rate. - Incorrect or stale context usage
rate. - Developer correction rate.

### 10.4 Initial acceptance targets

Targets below are hypotheses to validate, not claims of existing
performance:

-   At least 90% of checkpoint recovery tests restore all required
    structured fields.
-   At least 95% of webhook test events are processed idempotently
    without duplicate state changes.
-   At least 90% precision on a curated set of simple file-import
    dependency edges.
-   At least 90% of deliberately changed indexed files are identified in
    the test suite.
-   Context optimization demonstrates measurable token reduction on the
    benchmark set without a statistically meaningful regression in task
    quality.

## 11. Product Analytics and Evaluation

Every retrieval event should record, subject to privacy policy: -
Request/task ID. - Repository, branch and commit. - Agent and session
identifiers. - Candidate count and selected record IDs. - Selection
reasons and freshness outcomes. - Token estimate and actual
provider-reported usage when available. - Cache status and retrieval
latency. - Context package version. - Quality feedback or evaluation
outcome when available.

Baseline comparisons must be fair. A baseline could be a defined
repository summary plus task-relevant file bundle, or another
reproducible retrieval strategy. Do not compare against an arbitrary
inflated prompt.

## 12. Security, Privacy and Governance

-   Organization and repository access must be checked server-side.
-   Agents must have explicit identity and scoped permissions.
-   Shared context must not expose private developer context unless
    explicitly shared.
-   Git provider credentials should be stored in a dedicated secrets
    mechanism, never in prompt memory.
-   Webhook payloads must be authenticated and treated as untrusted
    input.
-   Repository contents and generated summaries may contain
    prompt-injection attempts; retrieved content must be treated as
    data, not instructions.
-   Store provenance and source references for all important context
    records.
-   Support data export and deletion according to configured policy.
-   Keep audit records for repository connection, access changes,
    context edits and agent actions.
-   Do not train models on customer code by default.

## 13. Risks and Mitigations

  -----------------------------------------------------------------------
  Risk                    Impact                  Mitigation
  ----------------------- ----------------------- -----------------------
  Parser misses dynamic   Incomplete graph and    Label static-analysis
  relationships           impact analysis         limits; combine parser,
                                                  SCIP and optional
                                                  runtime/test evidence.

  Stale context survives  Incorrect agent         Commit-aware
  a change                implementation          invalidation, freshness
                                                  checks and
                                                  revalidation.

  False-positive impact   Alert fatigue           Explain edge paths,
  warnings                                        confidence and
                                                  evidence; allow
                                                  acknowledgement.

  Compression drops       Quality regression      Preserve structured
  important details                               critical fields;
                                                  evaluate against task
                                                  quality.

  Cross-tenant data       Severe security         Tenant-scoped queries,
  leakage                 incident                authorization tests and
                                                  isolation audits.

  Agent/provider          Integration             Versioned REST/MCP
  differences             inconsistency           contracts and
                                                  conformance tests.

  Excessive initial scope Delayed MVP             Implement the proof
                                                  scenario first; defer
                                                  advanced graph and
                                                  automation features.

  Database or extension   Deployment instability  Pin tested versions and
  version incompatibility                         validate extension
                                                  compatibility in CI
                                                  before upgrades.

  AI-generated            Incorrect shared memory Explicit status,
  assumptions become                              provenance and
  facts                                           human/automated
                                                  verification workflow.
  -----------------------------------------------------------------------

## 14. Release Plan

### Release 0: Foundation

-   Authentication, organizations and repository model.
-   PostgreSQL schema and migrations.
-   GitHub authorization and webhook verification.
-   Basic repository indexing.

### Release 1: Shared context MVP

-   Context records and provenance.
-   File/symbol retrieval.
-   MCP and REST APIs.
-   Checkpoint create/recover.
-   Basic dashboard.

### Release 2: Synchronization and impact

-   Incremental reindexing.
-   Commit-aware invalidation.
-   Dependency traversal.
-   Agent/task subscriptions and warnings.

### Release 3: Context optimization

-   Relevance ranking.
-   Deduplication and compression.
-   Context budgets and cache.
-   Token telemetry and evaluation.

### Release 4: Visual intelligence and production hardening

-   Interactive dependency and impact graph.
-   Context health and analytics.
-   Security, reliability and load testing.
-   Deployment and operational documentation.

## 15. Open Product Decisions

These decisions should be resolved before a public production launch:

1.  GitHub-only launch or GitHub plus GitLab?
2.  Hosted SaaS, self-hosted deployment, or both?
3.  Which IDE/agent environments are officially supported first?
4.  What data retention defaults should apply to conversation-derived
    context?
5.  Which languages receive first-class semantic indexing?
6.  Should organizations be able to bring their own embedding model?
7.  What is the initial pricing metric: seats, repositories, agent usage
    or indexed code volume?
8.  Which notifications are real-time and which are pull-based?

## 16. Definition of Done

A feature is complete only when: - Its API and data contracts are
documented. - Authorization and tenant isolation are tested. - Failure
and retry behavior is defined. - Unit and integration tests pass. -
Observability is added. - Provenance and freshness behavior are defined
where relevant. - UI states include loading, empty, error and
partial-coverage cases. - The feature is tested against the
two-developer/two-agent proof scenario. - Documentation explains
limitations and supported environments.

------------------------------------------------------------------------

**End of PRD**
