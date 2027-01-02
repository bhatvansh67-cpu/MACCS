import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";

test("home & settings: no analytics fan-out, live ping badge, rotate, revoke error, single h1 audit tab", async ({ page }) => {
  let analyticsCalls = 0;
  const recentIso = new Date(Date.now() - 120_000).toISOString();

  await page.route(`${API}/**`, async (route) => {
    const req = route.request();
    const url = req.url();
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });

    if (url.includes("/analytics")) {
      analyticsCalls += 1;
      return json({});
    }
    if (url.includes("/auth/providers")) {
      return json({ github_oauth_enabled: true, dev_login_enabled: true });
    }
    if (url.includes("/auth/me")) {
      return json({
        kind: "user",
        user_id: "u1",
        username: "vansh",
        organizations: [{ organization_id: "org1", name: "Acme", slug: "acme", role: "owner" }],
      });
    }
    if (url.includes("/github/repos")) {
      return json({ configured: false, repos: [] });
    }
    if (url.includes("/repositories")) {
      return json({
        items: [
          {
            id: "r1",
            organization_id: "org1",
            owner: "acme",
            name: "payments",
            full_name: "acme/payments",
            default_branch: "main",
            visibility: "private",
            last_indexed_commit: "abcdef123456",
            index_status: "indexed",
            index_coverage: {},
          },
        ],
      });
    }
    if (url.includes("/agents/ag1/keys/k1/rotate") && req.method() === "POST") {
      return json({ api_key: "maccs_ak_rotated_secret_value" });
    }
    if (url.includes("/agents/ag1/keys/k1") && req.method() === "DELETE") {
      return json({ error: { code: "http_403", message: "Organization admin role required" } }, 403);
    }
    if (url.includes("/agents/ag1/keys")) {
      return json([
        {
          id: "k1",
          name: "default",
          key_prefix: "9f2a1c",
          scopes: ["*"],
          last_used_at: recentIso,
          revoked_at: null,
        },
      ]);
    }
    if (url.includes("/agents")) {
      return json({
        items: [{ id: "ag1", organization_id: "org1", name: "vansh-antigravity", client_type: "mcp", is_active: true }],
      });
    }
    if (url.includes("/audit")) {
      return json([
        {
          id: "ev1",
          created_at: recentIso,
          actor_type: "user",
          action: "agent_key.rotated",
          resource_type: "api_credential",
          resource_id: "k1",
        },
      ]);
    }
    return json({});
  });

  // 1. Mission Control (/): shows repo + live ping without per-repo analytics fan-out
  await page.goto("/");
  await expect(page.getByText("acme/payments")).toBeVisible();
  await expect(page.getByText(/AI editor connected/)).toBeVisible();
  expect(analyticsCalls).toBe(0);

  // 2. Navigate to Settings (/settings): live connected badge, Rotate, Revoke 403 alert, Audit tab
  await page.getByRole("link", { name: "Manage editors" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Team & Settings/ })).toBeVisible();
  await expect(page.getByText(/Connected — last seen 2m ago/).first()).toBeVisible();

  await page.getByRole("button", { name: "Rotate" }).click();
  await expect(page.getByText("maccs_ak_rotated_secret_value", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Organization admin role required" })).toBeVisible();

  await page.getByRole("tab", { name: "Audit Log" }).click();
  await expect(page.getByText("agent_key.rotated")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  const axeRes = await new AxeBuilder({ page }).analyze();
  const bad = axeRes.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(bad, JSON.stringify(bad.map((v) => v.id))).toEqual([]);
});
