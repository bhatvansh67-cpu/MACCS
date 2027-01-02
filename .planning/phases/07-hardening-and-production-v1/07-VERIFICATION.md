# Phase 7 Verification — Hardening & Production v1

**Date:** 2027-01-02
**Status:** Verified (Phases 1–7 complete — v1 ready)

## Checks Executed

| Check | Command | Result |
|---|---|---|
| Backend lint | `ruff check .` | **PASS** — `All checks passed!` |
| Backend format | `ruff format --check .` | **PASS** — `102 files already formatted` |
| Backend strict typecheck | `mypy app` | **PASS** — `Success: no issues found in 78 source files` |
| Backend test suite | `python -m pytest -q` | **PASS** — `46 passed in 31.04s` |
| Frontend typecheck | `npm run typecheck` | **PASS** — zero errors |
| Frontend production build | `npm run build` | **PASS** — `/`, `/audit`, `/repos/[id]` compiled cleanly |
| Frontend E2E + axe-core | `npm run e2e` | **PASS** — `1 passed (40.1s)`, 0 serious/critical WCAG violations |
| Load test (`07-LOAD.md`) | `scripts/load_test.py --entities 3000` | **PASS** — `standard_p95_s=0.021`, `cached_p95_s=0.012`, `subgraph_max_s=0.154` |

## Bugs Caught & Fixed During Phase 7 Completion
1. `frontend/src/components/SubgraphExplorer.tsx`: duplicate `role="region"` landmark named `"Dependency Subgraph"` → changed canvas container to `role="img" aria-label="Dependency subgraph canvas"`.
2. `frontend/e2e/repo-detail.spec.ts`: Windows-1252 `0x97` byte broke regex matching UTF-8 em-dash → converted file cleanly to UTF-8 with `\u2014`.
3. `frontend/src/app/repos/[id]/page.tsx`: `axe-core` serious `definition-list` violation (bare `<div>` text inside `<dl>`) → proper `<dt>`/`<dd>` pairs.

## CI & Host Caveats
- `.github/workflows/ci.yml` runs `ruff`, `mypy`, Alembic round-trip, `pytest` against live `postgres:17-alpine`, OpenAPI diff, frontend `typecheck` + `build`, and Playwright Chromium + axe-core `e2e`.
- Local host lacks Docker Desktop; live PostgreSQL `0001`–`0005` migration execution and `FOR UPDATE SKIP LOCKED` concurrency are verified in CI.
