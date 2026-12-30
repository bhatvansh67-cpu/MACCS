---
phase: "04"
slug: "sync-invalidation-and-impact"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-12-30"
---

# Phase 04 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | `pytest 9.2.0` + `pytest-asyncio` + `aiosqlite` (local) / `postgres:17-alpine` (CI); Next.js `tsc --noEmit` + `next build` |
| **Config file** | `backend/pyproject.toml` / `frontend/tsconfig.json` |
| **Quick run command** | `Set-Location "D:\MACCS\MACCS\backend"; uv run ruff check .; uv run mypy app; uv run pytest -q` |
| **Full suite command** | `Set-Location "D:\MACCS\MACCS\backend"; uv run ruff check .; uv run ruff format --check .; uv run mypy app; uv run pytest -v; uv run python -m app.scripts.export_openapi; git diff --exit-code ../contracts/openapi/openapi.json; Set-Location "D:\MACCS\MACCS\frontend"; npm run typecheck; npm run build` |
| **Estimated runtime** | ~10 seconds (quick) / ~25 seconds (full) |

---

## Sampling Rate

- **After every task commit:** Run `Set-Location "D:\MACCS\MACCS\backend"; uv run ruff check .; uv run mypy app; uv run pytest -q`
- **After every plan wave:** Run full suite command + Alembic `0002` SQLite upgrade/downgrade/upgrade round-trip
- **Before `/gsd-verify-work`:** Full suite + `backend/tests/test_mvp_gate_e2e.py` green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | REQ-045, REQ-083 | T-04-01 | `ImpactAcknowledgement` enforces non-null `organization_id` and reversible Alembic `0002` round-trip | migration + unit | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_tenant_isolation_and_keys.py -q` | ✅ / ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | REQ-016, REQ-042 | — | Declaration signatures & `content_sha256` distinguish untouched, body-only, and signature/deleted TS/JS entities | unit | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_incremental_sync_and_pr.py -q` | ❌ W0 | ⬜ pending |
| 04-01-03 | 01 | 1 | REQ-016, REQ-042, REQ-046, REQ-047 | T-04-02 | Same-repo `pull_request` syncs `head.sha` on `head.ref` without leaking onto `default_branch`; external fork PRs return `ignored_fork_pr` | integration | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_incremental_sync_and_pr.py -q` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 2 | REQ-044, REQ-043 | — | NetworkX 0-1 hop reverse-dependency traversal (`max_depth=3` hard, `1` soft) persists `ImpactResult` in place without sibling pollution | unit + integration | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_impact_and_freshness.py -q` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 2 | REQ-021, REQ-043, REQ-045, NFR-006 | T-04-03 | Cross-commit `stable_key` freshness preserves `verification_status`, replaces superseded `TaskEntityLink` rows, and frames responses with `untrusted_data=True` | integration | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_impact_and_freshness.py -q` | ❌ W0 | ⬜ pending |
| 04-03-01 | 03 | 3 | REQ-083, NFR-006 | T-04-04 | `/api/v1/impact/*` & FastMCP tools enforce `404` cross-tenant isolation and bind acknowledgements strictly to authenticated `ActorContext` | integration | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_impact_and_freshness.py tests/test_mcp_server.py -q` | ❌ W0 | ⬜ pending |
| 04-03-02 | 03 | 3 | REQ-070 | — | `frontend/src/app/repos/[id]/page.tsx` renders accessible `freshness:` badges & Impact Warnings Acknowledge UI | typecheck + build | `Set-Location "D:\MACCS\MACCS\frontend"; npm run typecheck; npm run build` | ✅ | ⬜ pending |
| 04-03-03 | 03 | 3 | REQ-016, REQ-021, REQ-042–REQ-047, REQ-083, NFR-006 | T-04-05 | Parameterized `N`-user × `M`-agent (`>=3` × `>=3`) MVP Gate E2E suite passes end-to-end with prompt-injection payload framing | E2E | `Set-Location "D:\MACCS\MACCS\backend"; uv run pytest tests/test_mvp_gate_e2e.py -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `backend/migrations/versions/0002_impact_acknowledgements.py` — reversible migration for `impact_acknowledgements` (`D-09`)
- [ ] `backend/tests/test_incremental_sync_and_pr.py` — incremental sync, parent AST reuse, merges/force-push, and PR fork isolation tests
- [ ] `backend/tests/test_impact_and_freshness.py` — NetworkX traversal, tiered freshness, `TaskEntityLink` cleanup, and per-actor ack isolation tests
- [ ] `backend/tests/test_mvp_gate_e2e.py` — parameterized `N`-user × `M`-agent (`>=3` × `>=3`) MVP Gate E2E proof suite

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-30
