import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";
const REPO = "11111111-1111-1111-1111-111111111111";

test("repo detail: keyboard node list, expand, resolve conflict, axe clean", async ({ page }) => {
  let resolved = false;
  await page.route(`${API}/**`, async (route) => {
    const url = route.request().url();
    const json = (body: unknown) => route.fulfill({ json: body });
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
    if (url.includes("/checkpoints/history")) return json([]);
    if (url.includes("/branches")) return json([]);
    if (url.includes("/impact/")) return json({ repository_id: REPO, branch: "main", commit_sha: "abc", items: [], total: 0, untrusted_data: true, trust_notice: "" });
    if (url.includes("/activity")) return json({ recent_contexts: [], recent_checkpoints: [] });
    if (url.includes("/contexts")) return json({ items: [] });
    if (url.includes("/subscriptions/stream")) return route.abort();
    if (url.includes(`/repositories/${REPO}`))
      return json({ id: REPO, organization_id: "o", owner: "o", name: "r", full_name: "o/r", default_branch: "main", visibility: "private", last_indexed_commit: "abc", index_status: "indexed", index_coverage: {} });
    return json({});
  });

  await page.goto(`/repos/${REPO}`);
  await expect(page.getByRole("region", { name: "Dependency Subgraph" })).toBeVisible();

  // Keyboard-only: open node list, focus a node button, activate, expand.
  await page.getByText("Keyboard-accessible node list").click();
  const nodeBtn = page.getByRole("button", { name: /a\.ts \u2014 changed/ });
  await nodeBtn.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Expand neighborhood" })).toBeVisible();
  await expect(page.getByText("status: changed")).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();
  const bad = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad, JSON.stringify(bad.map((v) => v.id))).toEqual([]);

  await page.getByRole("button", { name: /Resolve: keep aaaaaaaa/ }).click();
  await expect(page.getByText("No open conflicts.")).toBeVisible();
});
