/**
 * F02-T10 agent workflow UI on the real agent-runtime: the run uses the signed-in user's token
 * (forwarded to the financial and portfolio services) and the trace comes from Postgres.
 * portfolio_health calls no model, so nothing paid is used.
 */
import { expect, test } from "@playwright/test";
import { signIn, sql, TENANT, uuid } from "./helpers";

const withData = uuid();
const withoutData = uuid();

test.beforeAll(() => {
  sql(`INSERT INTO financial_snapshots (id, tenant_id, startup_id, snapshot_date, arr, burn_rate, cash_on_hand,
        runway_months, raw_kpis_json, review_required, guard_flags_json)
       VALUES ('${uuid()}', '${TENANT}', '${withData}', CURRENT_DATE, 4200000, 250000, 3000000, 12,
        '{"arr": 4200000, "burn_rate": 250000, "cash_on_hand": 3000000}'::json, false, '[]'::json)`);
});
test.afterAll(() => {
  sql(`DELETE FROM execution_traces WHERE workflow_id IN (SELECT id FROM workflows WHERE startup_id IN ('${withData}', '${withoutData}'))`);
  sql(`DELETE FROM workflows WHERE startup_id IN ('${withData}', '${withoutData}')`);
  sql(`DELETE FROM financial_snapshots WHERE startup_id = '${withData}'`);
});

async function runPortfolioHealth(page: import("@playwright/test").Page, startupId: string) {
  await page.goto("/workflows");
  await page.selectOption("#wf-type", "portfolio_health");
  await page.fill("#wf-startup", startupId);
  await page.getByRole("button", { name: "Run workflow" }).click();
  await page.waitForURL(/\/workflows\?id=/);
}

test("a workflow runs with the user's permissions and its trace is shown", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/workflows");
  await runPortfolioHealth(page, withData);
  await expect(page.getByText("completed")).toBeVisible();
  const rows = page.getByRole("row").filter({ hasText: "OK (HTTP 200)" });
  await expect(rows).toHaveCount(4);
  await expect(page.getByRole("row").nth(1)).toContainText("financial agent");
  await expect(page.getByRole("row").nth(1)).toContainText("GET financial:/v1/financial/{startup_id}/kpis");
});

test("a failing step is explained (the startup has no data in this workspace)", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/workflows");
  await runPortfolioHealth(page, withoutData);
  await expect(page.getByText("failed", { exact: true })).toBeVisible();
  await expect(page.getByText("Failed: not found in this workspace (HTTP 404)")).toBeVisible();
});

test("the form refuses an invalid startup id before calling the service", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/workflows");
  let called = false;
  page.on("request", (r) => { if (r.url().includes("/svc/agent-runtime/v1/workflows/run")) called = true; });
  await page.fill("#wf-startup", "not-an-id");
  await page.getByRole("button", { name: "Run workflow" }).click();
  await expect(page.getByText("Enter the startup's ID (a UUID).")).toBeVisible();
  expect(called).toBe(false);
});
