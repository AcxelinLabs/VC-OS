import { expect, test } from "@playwright/test";
import { signIn, sql, TENANT, uuid } from "./helpers";

/**
 * F19-NR-20 against the real stack: Keycloak sign-in, the real eval service on the test Postgres
 * (RLS as svc_eval). Usage rows are seeded with SQL (as the eval consumer stores them) — no model
 * is called. The other tenant's row must never appear.
 */
const mine = uuid();
const theirs = uuid();

test.beforeAll(() => {
  const insert = (id: string, tenant: string, model: string, cost: number, purpose: string) =>
    sql(`INSERT INTO usage_records (id, tenant_id, occurred_at, kind, purpose, task_type, model, provider, hosting,
      input_tokens, output_tokens, cache_write_tokens, cache_read_tokens, calls, cost_usd, escalated, provisional)
      VALUES ('${id}', '${tenant}', now(), 'llm', '${purpose}', 'analysis', '${model}', 'anthropic', 'api',
      12000, 800, 0, 4000, 3, ${cost}, false, false)`);
  insert(mine, TENANT, "anthropic:claude-sonnet-5-5", 0.4321, "e2e.usage.mine");
  insert(theirs, "fund-other", "anthropic:claude-opus-4-6", 98.7654, "e2e.usage.theirs");
});

test.afterAll(() => {
  sql(`DELETE FROM usage_records WHERE id IN ('${mine}', '${theirs}')`);
});

test("a tenant admin sees this week's AI cost on the dashboard and the breakdown on the usage page", async ({ page }) => {
  await signIn(page, "admin@vcfund.com");
  const card = page.getByRole("region", { name: "AI usage cost" });
  await expect(card.getByText("This week so far")).toBeVisible();
  await expect(card.getByText("$0.43")).toBeVisible();                         // this week: the seeded $0.4321
  await expect(card).not.toContainText("$98.77");

  await page.getByRole("link", { name: "Usage & cost" }).click();
  await expect(page.getByRole("heading", { name: "AI usage & cost" })).toBeVisible();
  await page.getByRole("button", { name: /week in progress/ }).click();
  const models = page.getByRole("table", { name: "By model and tool" });
  await expect(models.getByText("Claude sonnet 5.5")).toBeVisible();
  await expect(page.getByRole("table", { name: "By feature" }).getByText("e2e.usage.mine")).toBeVisible();
  await expect(page.getByText("e2e.usage.theirs")).toHaveCount(0);           // another tenant's usage
  await expect(page.getByText("$98.77")).toHaveCount(0);
});

test("non-admins get no usage link, no dashboard card and a permission message", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("region", { name: "AI usage cost" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Usage & cost" })).toHaveCount(0);
  await page.goto("/usage");
  await expect(page.getByText("You do not have access to this page.")).toBeVisible();
});
