import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";
const REPO = "11111111-1111-1111-1111-111111111111";

test("repo detail: 4 tabs, code map drawer + fit, verified new decision, pagination, axe clean", async ({ page }) => {
  let resolved = false;
  let createdTitle: string | null = null;
  let postedVerificationStatus: string | undefined;

  const extraRecord = {
    id: "ctx-page-2",
    title: "Archived token cache invariant",
    content: "Invalidate cache on schema bump",
    context_type: "implementation_fact",
    verification_status: "verified",
    freshness_status: "current",
    source_type: "developer",
    source_reference: "src/cache.ts",
    scope: "shared",
    valid_from_commit: "abc",
    created_at: new Date().toISOString(),
  };

  await page.route(`${API}/**`, async (route) => {
    const req = route.request();
    const url = req.url();
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });
    if (url.includes("/subgraph"))
      return json({
        commit_sha: "abc",
        truncated: false,
        total_entities: 2,
        nodes: [
          { id: "file:a.ts", label: "a.ts", entity_type: "file", file_path: "a.ts", changed: true, impact_severity: null, task_ids: ["T1"], context_count: 1, status_label: "changed" },
          { id: "file:b.ts", label: "b.ts", entity_type: "file", file_path: "b.ts", changed: false, impact_severity: "high", task_ids: [], context_count: 0, status_label: "high_impact" },
        ],
        edges: [{ id: "e1", source: "file:b.ts", target: "file:a.ts", edge_type: "imports", line_style: "solid" }],
      });
    if (url.includes("/analytics"))
      return json({
        retrieval_summary: { total_requests: 2, cache_hit_rate: 0.5, total_estimated_tokens: 10, p50_latency_ms: 1, p95_latency_ms: 2 },
        context_health: { total_records: 1, by_freshness_status: { current: 1 }, open_conflicts: resolved ? 0 : 1, unacknowledged_impacts: 0 },
      });
    if (url.includes("/contexts/conflicts/") && url.includes("/resolve")) {
      resolved = true;
      return json({ id: "c1", status: "resolved" });
    }
    if (url.includes("/contexts/conflicts"))
      return json(resolved ? [] : [{ id: "c1", record_a_id: "aaaaaaaa-1", record_b_id: "bbbbbbbb-2", reason: "Contradiction", status: "open" }]);
    if (url.includes("/contexts") && req.method() === "POST") {
      const payload = req.postDataJSON() as {
        title: string;
        content: string;
        source_reference: string;
        context_type: string;
        scope: string;
        verification_status?: string;
      };
      createdTitle = payload.title;
      postedVerificationStatus = payload.verification_status;
      return json({
        id: "ctx-new",
        title: payload.title,
        content: payload.content,
        context_type: payload.context_type,
        verification_status: payload.verification_status ?? "proposed",
        freshness_status: "current",
        source_type: "developer",
        source_reference: payload.source_reference,
        scope: payload.scope,
        valid_from_commit: "abc",
        created_at: new Date().toISOString(),
      }, 201);
    }
    if (url.includes("/contexts")) {
      const offsetMatch = url.match(/offset=(\d+)/);
      const offset = offsetMatch ? Number(offsetMatch[1]) : 0;
      if (offset > 0) {
        return json({ items: [extraRecord], total: 2 });
      }
      return json({
        items: createdTitle
          ? [{
              id: "ctx-new",
              title: createdTitle,
              content: "Retry with backoff",
              context_type: "architecture_decision",
              verification_status: postedVerificationStatus ?? "proposed",
              freshness_status: "current",
              source_type: "developer",
              source_reference: "src/retry.ts",
              scope: "shared",
              valid_from_commit: "abc",
              created_at: new Date().toISOString(),
            }]
          : [],
        total: createdTitle ? 2 : 0,
      });
    }
    if (url.includes("/checkpoints/history")) return json([]);
    if (url.includes("/branches")) return json([]);
    if (url.includes("/impact/")) return json({ repository_id: REPO, branch: "main", commit_sha: "abc", items: [], total: 0, untrusted_data: true, trust_notice: "" });
    if (url.includes("/activity")) return json({ recent_contexts: [], recent_checkpoints: [] });
    if (url.includes("/subscriptions/stream")) return route.abort();
    if (url.includes(`/repositories/${REPO}`))
      return json({ id: REPO, organization_id: "o", owner: "o", name: "r", full_name: "o/r", default_branch: "main", visibility: "private", last_indexed_commit: "abc", index_status: "indexed", index_coverage: {} });
    return json({});
  });

  await page.goto(`/repos/${REPO}`);

  // 1. Default tab: Activity & Review with side-by-side conflict resolution
  await expect(page.getByRole("tab", { name: /Activity & Review/ })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("button", { name: /Resolve: keep aaaaaaaa/ }).click();
  await expect(page.getByText("No open conflicts.")).toBeVisible();

  // 2. Code Map tab: Fit view + search filter + keyboard node list + right-side inspector drawer
  await page.getByRole("tab", { name: /Code Map/ }).click();
  await expect(page.getByRole("region", { name: "Dependency Subgraph" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Fit view" })).toBeVisible();
  await page.getByLabel("Filter graph nodes").fill("a.ts");
  await expect(page.getByText("Showing 1 of 2 entities")).toBeVisible();
  await page.getByLabel("Filter graph nodes").fill("");
  await page.getByText("Keyboard-accessible node list").click();
  const nodeBtn = page.getByRole("button", { name: /a\.ts \u2014 changed/ });
  await nodeBtn.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Expand neighborhood" })).toBeVisible();
  await expect(page.getByText("status: changed")).toBeVisible();

  const mapResults = await new AxeBuilder({ page }).analyze();
  const mapBad = mapResults.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(mapBad, JSON.stringify(mapBad.map((v) => v.id))).toEqual([]);

  // 3. Memory & Decisions tab: + New Decision saves as verified + Load more contexts pagination
  await page.getByRole("tab", { name: /Memory & Decisions/ }).click();
  await page.getByRole("button", { name: "+ New Decision" }).click();
  await page.getByLabel("Title").fill("Use exponential backoff");
  await page.getByLabel("Source file / reference").fill("src/retry.ts");
  await page.getByLabel("Content").fill("Retry with backoff");
  await page.getByRole("button", { name: "Save Decision" }).click();
  await expect(page.getByText("Use exponential backoff")).toBeVisible();
  expect(postedVerificationStatus).toBe("verified");
  await page.getByRole("button", { name: /Load more contexts/ }).click();
  await expect(page.getByText("Archived token cache invariant")).toBeVisible();

  // Verify Activity & Review does NOT flag the human's decision as unverified
  await page.getByRole("tab", { name: /Activity & Review/ }).click();
  await expect(page.getByText(/All synced/)).toBeVisible();

  // 4. Efficiency & Health tab
  await page.getByRole("tab", { name: /Efficiency & Health/ }).click();
  await expect(page.getByText("Cache hit rate")).toBeVisible();
});
