# Phase 7 UI Review — MACCS Dashboard (Retroactive 6-Pillar Audit)

**Date:** 2027-01-02
**Scope:** `frontend/src/app/{layout.tsx,globals.css,page.tsx,audit/page.tsx,repos/[id]/page.tsx}` and `frontend/src/components/SubgraphExplorer.tsx`
**Automated Gate Baseline:** `npm run typecheck` PASS, `npm run build` PASS, `npm run e2e` (`axe-core`) PASS (0 serious/critical WCAG violations on `/repos/[id]`).

---

## Pillar Scorecard (1 = Critical Gaps · 2 = Functional/Rough · 3 = Solid · 4 = Production Polish)

| Pillar | Score | Summary |
|---|---|---|
| **1. Copywriting & Microcopy** | **2 / 4** | Clear functional labels and honest empty states, but raw JSON/ISO strings leak to UI and `"Register via the API"` pushes users out of the app. |
| **2. Visuals & Aesthetics** | **2 / 4** | Clean dark-slate base, but zero design tokens, unstyled `<dl>` metrics & `/audit` table, and Cytoscape graph lacks zoom/fit controls or readable node spacing. |
| **3. Color & Accessibility** | **3 / 4** | Strong non-color graph status encoding (text labels + border styles), semantic `<dl>/<dt>/<dd>`, keyboard node list, and `axe-core` clean — docked for missing focus rings on secondary buttons and missing `aria-current`. |
| **4. Typography & Spacing** | **2 / 4** | Uses browser default sans/mono with no font scale or line-height tuning; `/audit` table has zero cell padding/borders; `font-size: 9` Cytoscape labels overlap on larger graphs. |
| **5. Layout & Navigation** | **1 / 4** | **`/audit` is completely unlinked** from the header nav. `/repos/[id]` stacks 7 sections into a single long vertical scroll with no tabs, anchor nav, or back link. |
| **6. Interaction & Experience** | **2 / 4** | Core verify/dispute/resolve/acknowledge actions work, but OAuth dumps raw JSON, `Promise.all` makes one failed fetch kill the whole repo page, no create-repo/key/context forms, and no loading/empty states for graph or audit. |

**Overall:** **12 / 24 (2.0 / 4.0 — Functional MVP, Needs Polish Before User Launch)**

---

## Detailed Findings & Exact Locations

### P0 — Fix First (High Impact, Small Diff)
1. **Unlinked `/audit` page & no back link on `/repos/[id]`** (`frontend/src/app/layout.tsx:22–26`)
   - Header only shows `Repositories` (`/`). Add `Audit Log` (`/audit`) link and a subtle `← Repositories` breadcrumb on `/repos/[id]`.
2. **GitHub OAuth callback returns raw JSON instead of redirecting** (`backend/app/api/v1/auth.py`)
   - Users clicking **Sign in with GitHub** land on raw JSON (`{"kind":"user",...}`) and must manually go back to `http://localhost:3000`. Redirect (`302`) to `settings.frontend_url`.
3. **All-or-nothing `Promise.all` fetch on repo detail** (`frontend/src/app/repos/[id]/page.tsx:52–61`)
   - If a single secondary endpoint (`/analytics`, `/checkpoints/history`, `/contexts/conflicts`) fails, the entire page disappears behind one error box. Switch to `Promise.allSettled` so healthy sections still render.
4. **Unstyled `/audit` table + missing loading/empty/401 states** (`frontend/src/app/audit/page.tsx:41–86`)
   - Add table padding, borders, row hover, loading indicator, empty state (`"No audit events match your filter."`), formatted timestamps, and a friendly sign-in link on `401`. Also note `/audit` was **not** scanned by `axe-core` in `repo-detail.spec.ts`.

### P1 — Next Polish Pass
5. **No `focus-visible` ring on secondary buttons**
   - Missing `focus:outline-none focus:ring-2` on: `Sign out` (`page.tsx:76`), `Resolve` (`repos/[id]/page.tsx:241`), `Verify` / `Dispute` (`repos/[id]/page.tsx:373–385`), `Expand neighborhood` (`SubgraphExplorer.tsx:143`), `Clear focus` (`SubgraphExplorer.tsx:116`), and `Export CSV` (`audit/page.tsx:53`).
6. **`SubgraphExplorer` usability gaps** (`frontend/src/components/SubgraphExplorer.tsx`)
   - No loading state or empty state (blank dark box when 0 nodes match).
   - No **Fit / Reset view** button; `cose` re-layouts unpredictably on every filter click.
   - `font-size: 9` labels become crowded beyond ~30 nodes; hide labels on low-zoom or bump slightly + add `padding: 24`.
7. **Token & Context Health KPIs look like plain text** (`frontend/src/app/repos/[id]/page.tsx:194–223`)
   - Wrap each `<dt>`/`<dd>` pair in a simple card (`rounded-lg border border-slate-800 bg-slate-900/50 p-3`, `<dt>` small muted uppercase, `<dd>` `text-lg font-semibold text-white`).
8. **Silent SSE disconnect** (`frontend/src/app/repos/[id]/page.tsx:83–95`)
   - `es.onerror = () => es.close()` gives no feedback. Show a tiny `Live` / `Offline` pill next to the repo status.
9. **In-place toast/action feedback & button pending state**
   - Action buttons (`Trigger Indexing`, `Verify`, `Dispute`, `Resolve`, `Acknowledge`) don't disable while in-flight, allowing accidental double-submits.

### P2 — Product Completeness & Design System (Post-v1)
10. **Missing core creation workflows in UI:** Register repository, create/rotate/revoke `maccs_ak_` agent API keys, publish context record, filter/search context list, and manage retention policy.
11. **Single-column scroll overload on `/repos/[id]`:** Organize the 7 sections into tabs (`Overview & Health`, `Graph`, `Context & Conflicts`, `Impact & Branches`, `Checkpoints`) once more workflows land.
12. **Typography & design tokens:** Define `--font-sans` / `--font-mono` (e.g., `next/font` Inter + JetBrains Mono) and semantic surface/border/status tokens in `globals.css` `@theme`.
13. **Expand `axe-core` E2E coverage** to include `/` (signed out + signed in) and `/audit`.

---

## Recommended Next Step

If you want a quick, high-ROI polish commit, fix **P0 #1–#4 + P1 #5 & #7** (small diff, keeps existing architecture, makes every existing page feel cohesive and navigable). Let me know if you want me to implement those fixes now.
