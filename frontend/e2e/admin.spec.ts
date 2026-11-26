import { expect, test } from "@playwright/test";
import { kafkaPublish, removeTenantUsers, removeUserByEmail, signIn, sql, TENANT, uuid } from "./helpers";

/**
 * F29 administration console on the REAL stack: Keycloak sign-in, IAM (Keycloak Admin REST with
 * its service account, Postgres under RLS), real Kafka for notifications. No model is called.
 */

test.describe("tenant admin console", () => {
  const email = `e2e-${uuid().slice(0, 8)}@vcfund.com`;
  test.afterAll(async () => { await removeUserByEmail(email); });

  test("an admin adds a user (temporary password shown once), changes the role and removes them", async ({ page }) => {
    await signIn(page, "admin@vcfund.com");
    await page.getByRole("link", { name: "Users" }).click();
    const users = page.getByRole("table", { name: "Users" });
    await expect(users.getByText("analyst@vcfund.com")).toBeVisible();
    await expect(users.getByText("analyst@otherfund.com")).toHaveCount(0);           // another tenant's user

    await page.getByLabel("E-mail").fill(email);
    await page.getByLabel("First name").fill("Playwright");
    await page.getByLabel("Last name").fill("Tester");
    await page.getByLabel("New user's role").selectOption("viewer");
    await page.getByRole("button", { name: "Add user" }).click();
    await expect(page.getByTestId("temporary-password")).toHaveText(/^.{16}$/);
    await page.getByRole("button", { name: "Done" }).click();
    await expect(page.getByTestId("temporary-password")).toHaveCount(0);             // never shown again

    const row = users.getByRole("row", { name: new RegExp(email) });
    await row.getByRole("combobox").selectOption("partner");
    await page.reload();
    await expect(page.getByRole("table", { name: "Users" }).getByRole("row", { name: new RegExp(email) })
      .getByRole("combobox")).toHaveValue("partner");

    const fresh = page.getByRole("table", { name: "Users" }).getByRole("row", { name: new RegExp(email) });
    await fresh.getByRole("button", { name: "Remove" }).click();
    await fresh.getByRole("button", { name: "Confirm remove" }).click();
    await expect(page.getByRole("table", { name: "Users" }).getByText(email)).toHaveCount(0);
  });

  test("the only admin cannot demote themselves (the reason is shown)", async ({ page }) => {
    await signIn(page, "admin@vcfund.com", "/admin/users");
    const self = page.getByRole("table", { name: "Users" }).getByRole("row", { name: /admin@vcfund\.com/ });
    await self.getByRole("combobox").selectOption("analyst");
    await expect(self.getByRole("alert")).toContainText("only active admin");
    await page.reload();
    await expect(page.getByRole("table", { name: "Users" }).getByRole("row", { name: /admin@vcfund\.com/ })
      .getByRole("combobox")).toHaveValue("admin");
  });

  test("workspace settings are saved with a version and validated", async ({ page }) => {
    await signIn(page, "admin@vcfund.com", "/admin/settings");
    const budget = page.getByLabel(/Monthly AI budget/);
    await budget.fill("-3");
    await page.getByRole("button", { name: "Save settings" }).click();
    await expect(page.getByText(/A dollar amount from 0/)).toBeVisible();
    const value = String(100 + Math.floor(Math.random() * 900));
    await budget.fill(value);
    await page.getByRole("button", { name: "Save settings" }).click();
    await expect(page.getByRole("status")).toContainText(/Saved \(version \d+\)/);
    await page.reload();
    await expect(page.getByLabel(/Monthly AI budget/)).toHaveValue(value);
  });

  test("non-admins see neither the console nor its pages", async ({ page }) => {
    await signIn(page, "analyst@vcfund.com");
    await expect(page.getByRole("link", { name: "Users" })).toHaveCount(0);
    await page.goto("/admin/users");
    await expect(page.getByText("You do not have access to this page.")).toBeVisible();
  });
});

test.describe("notifications", () => {
  const ids: string[] = [];
  test.afterAll(() => { if (ids.length) sql(`DELETE FROM notifications WHERE id IN (${ids.map((i) => `'${i}'`).join(",")})`); });

  test("a notification published on Kafka reaches the admin's bell, not the analyst's", async ({ page }) => {
    const id = uuid();
    ids.push(id);
    kafkaPublish("vc.notification.requested", { event_id: id, tenant_id: TENANT, occurred_at: new Date().toISOString(),
      kind: "weekly_cost_report", recipient_role: "admin", params: { week: "2026-W47", cost: "$12.34" } });
    await signIn(page, "admin@vcfund.com");
    const bell = page.getByRole("button", { name: /^Notifications/ });
    await expect(async () => {
      await page.reload();
      await expect(page.getByRole("button", { name: /^Notifications, \d+ unread/ })).toBeVisible({ timeout: 3000 });
    }).toPass({ timeout: 60_000 });
    await bell.click();
    const panel = page.getByRole("dialog", { name: "Notifications" });
    await expect(panel.getByText("Weekly AI cost for 2026-W47: $12.34")).toBeVisible();
    await panel.getByRole("button", { name: "Mark all read" }).click();
    await expect(page.getByTestId("unread-badge")).toHaveCount(0);

    await signIn(page, "analyst@vcfund.com", "/notifications");
    await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
    await expect(page.getByText("Weekly AI cost for 2026-W47: $12.34")).toHaveCount(0);
  });
});

test.describe("platform console", () => {
  const tenant = `e2e-ui-${uuid().slice(0, 8)}`;
  test.afterAll(async () => {
    await removeTenantUsers(tenant);
    sql(`DELETE FROM tenant_settings WHERE tenant_id = '${tenant}'`);
    sql(`DELETE FROM platform_tenants WHERE subject_tenant_id = '${tenant}'`);
    sql(`DELETE FROM iam_audit_log WHERE tenant_id = '${tenant}'`);
  });

  test("a platform admin creates, suspends and reactivates a tenant", async ({ page }) => {
    await signIn(page, "platform-admin@vcos.local", "/");
    await page.waitForURL(/\/platform$/);
    await expect(page.getByRole("link", { name: "Pipeline" })).toHaveCount(0);       // no VC-firm pages
    await page.getByLabel("Tenant id").fill(tenant);
    await page.getByLabel("Organisation name").fill("E2E UI Capital");
    await page.getByLabel("First admin e-mail").fill(`${tenant}@e2e.example`);
    await page.getByLabel("First name").fill("First");
    await page.getByLabel("Last name").fill("Admin");
    await page.getByRole("button", { name: "Create tenant" }).click();
    await expect(page.getByTestId("tenant-admin-password")).toHaveText(/^.{16}$/);

    const row = page.getByRole("table", { name: "Tenants" }).getByRole("row", { name: new RegExp(tenant) });
    await row.getByRole("button", { name: "Suspend" }).click();
    await row.getByRole("button", { name: "Confirm suspend" }).click();
    await expect(row.getByText("suspended")).toBeVisible();
    await row.getByRole("button", { name: "Reactivate" }).click();
    await expect(row.getByText("active")).toBeVisible();
    await expect(page.getByRole("heading", { name: "AI cost by tenant" })).toBeVisible();
  });

  test("existing workspaces (seeded firms) are added to the registry on request", async ({ page }) => {
    const before = sql(`SELECT coalesce(string_agg(quote_literal(subject_tenant_id), ','), '''''') FROM platform_tenants`);
    try {
      await signIn(page, "platform-admin@vcos.local", "/platform");
      await page.getByRole("button", { name: "Find existing tenants" }).click();
      await expect(page.getByRole("status").filter({ hasText: /Added \d+ existing tenant|No missing tenants/ })).toBeVisible();
      const table = page.getByRole("table", { name: "Tenants" });
      await expect(table.getByRole("row", { name: /fund-demo/ })).toBeVisible();
      await expect(table.getByRole("row", { name: /fund-other/ })).toBeVisible();
      await page.getByRole("button", { name: "Find existing tenants" }).click();          // second run adds nothing
      await expect(page.getByRole("status").filter({ hasText: "No missing tenants" })).toBeVisible();
    } finally {                                   // leave the shared test registry as it was before this test
      sql(`DELETE FROM platform_tenants WHERE subject_tenant_id NOT IN (${before}) AND display_name = subject_tenant_id`);
    }
  });

  test("the VC sign-in page offers no self-registration (founders only)", async ({ page }) => {
    await page.context().clearCookies();
    await page.goto("/dashboard");
    await page.waitForURL(/\/realms\/vc-os\/protocol\/openid-connect\/auth/);
    await expect(page.locator("#kc-form-login")).toBeVisible();
    await expect(page.getByRole("link", { name: /register/i })).toHaveCount(0);
  });

  test("a platform viewer can look but not change; a tenant admin cannot open it", async ({ page }) => {
    await signIn(page, "platform-viewer@vcos.local", "/platform");
    await expect(page.getByRole("heading", { name: "Platform" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Create tenant" })).toHaveCount(0);
    await signIn(page, "admin@vcfund.com", "/platform");
    await expect(page.getByText("You do not have access to this page.")).toBeVisible();
  });
});
