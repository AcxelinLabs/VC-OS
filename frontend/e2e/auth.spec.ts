import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("an anonymous visitor is sent to the real Keycloak sign-in page", async ({ page }) => {
  await page.goto("/approvals");
  await page.waitForURL(/localhost:58080\/realms\/vc-os\/protocol\/openid-connect\/auth/);
  await expect(page.locator("#username")).toBeVisible();
});

test("after sign-in the header shows the signed-in user, not a mock user", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com");
  await expect(page.getByText("analyst@vcfund.com").or(page.getByText("Analyst User"))).toBeVisible();
  await expect(page.getByText("Dev User")).toHaveCount(0);
});
