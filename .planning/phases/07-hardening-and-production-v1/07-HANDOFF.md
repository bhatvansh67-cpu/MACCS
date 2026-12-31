# Phase 7 Handoff (`07-hardening-and-production-v1`)

**Branch:** `wip/phase-7-hardening` (local only — NOT pushed to `origin`).
**Git root:** `D:\MACCS\MACCS`

## Done
- **07-01 (committed `fd84dbe`):** Audit search/export (`GET /api/v1/audit`, `/audit/export`), `RetentionPolicy` + reversible Alembic `0005_retention_policies`, tombstoning, repo erasure, daily worker sweep, `contracts/openapi/openapi.json` regenerated.
- **07-02 (committed `fd84dbe`):** Optional SCIP JSON ingestion (`POST /api/v1/repositories/{id}/scip`), security headers/body-size cap/rate-limit middleware (`app/core/security_headers.py`), prompt-injection regression tests.
- **Backend gate:** `ruff check .`, `ruff format --check .`, `mypy app` (78 files), Alembic `0004<->0005` SQLite round-trip, `pytest -q` (46 passed).
- **Load test (`07-LOAD.md`, run via `scripts/load_test.py --entities 3000`):**
  `entities=3000 standard_p95_s=0.021 cached_p95_s=0.012 subgraph_max_s=0.154 pass=True`
- **Artifacts ready on disk (this commit):**
  - `frontend/src/app/audit/page.tsx`
  - `frontend/playwright.config.ts`
  - `frontend/e2e/repo-detail.spec.ts` (Playwright + `@axe-core/playwright` installed, Chromium downloaded)
  - `scripts/load_test.py`
  - `docs/runbooks/operations.md`
  - `docs/runbooks/security-review.md`

## Exact Failure Point (Resume Here)
`npm --prefix frontend run e2e` failed at `frontend/e2e/repo-detail.spec.ts:46`:
```
strict mode violation: getByRole('region', { name: 'Dependency Subgraph' }) resolved to 2 elements:
1) <section class="space-y-3" aria-labelledby="graph-heading">…</section>
2) <div role="region" aria-label="Dependency Subgraph" ...></div>
```

## Remaining Steps to Finish Phase 7
1. Fix the strict-mode locator in `frontend/e2e/repo-detail.spec.ts:46` (e.g., use `.first()` or target `page.locator('section[aria-labelledby="graph-heading"]')` / remove duplicate `role="region"` in `frontend/src/components/SubgraphExplorer.tsx`).
2. Re-run `npm --prefix frontend run typecheck`, `npm --prefix frontend run build`, and `npm --prefix frontend run e2e`. Fix any axe-core violations if reported.
3. Add a `playwright` / E2E job to `.github/workflows/ci.yml`.
4. Write `07-01-SUMMARY.md`, `07-02-SUMMARY.md`, `07-03-SUMMARY.md`, and `07-VERIFICATION.md` under `.planning/phases/07-hardening-and-production-v1/`.
5. Update `.planning/ROADMAP.md` (mark Phase 7 & `07-01`..`07-03` complete) and `.planning/STATE.md` (`completed_phases: 7`, `completed_plans: 14`, `percent: 100`).
6. Commit locally (explicit file paths; do not commit `frontend/test-results/`). Do not push unless requested.
