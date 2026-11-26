/**
 * F04 founder journey on the real stack (TC-E2E-02): Keycloak's registration page (startup client),
 * the verification e-mail through a real SMTP server (Mailpit), onboarding with consent, an upload
 * through ingestion with the founder rules, and isolation from VC workspaces (R-TEN-07).
 * Nothing is mocked; no model is called.
 */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { mailpitLink, mailpitSubjects, removeUserByEmail, signIn, simplePdf, sql, uuid } from "./helpers";

const run = `r${Date.now().toString(36)}`;           // not digits only (see documents.spec.ts)
const email = `founder-${run}@e2e.example`;
const password = `Pw-${uuid().slice(0, 12)}!`;
const company = `Helios Grid ${run}`;

test.afterAll(async () => {
  const tenant = sql(`SELECT subject_tenant_id FROM platform_tenants WHERE display_name='${company}'`);
  await removeUserByEmail(email);
  if (!tenant) return;
  const docs = sql(`SELECT string_agg(quote_literal(id::text), ',') FROM raw_documents WHERE tenant_id='${tenant}'`);
  if (docs) {
    sql(`DELETE FROM document_chunks WHERE document_id::text IN (${docs})`);
    await fetch("http://localhost:58333/collections/vc_documents_e2e/points/delete", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filter: { must: [{ key: "tenant_id", match: { value: tenant } }] } }),
    }).catch(() => undefined);
  }
  for (const table of ["quota_reservations", "tenant_plans", "memo_versions", "memos", "ingestion_jobs", "raw_documents", "consent_records", "tenant_settings", "iam_audit_log"])
    sql(`DELETE FROM ${table} WHERE tenant_id='${tenant}'`);      // superuser cleanup (the trigger allows it)
  sql(`DELETE FROM platform_tenants WHERE subject_tenant_id='${tenant}'`);
});

test("a founder signs up, verifies the e-mail, creates a workspace and uploads a deck", async ({ page }) => {
  test.setTimeout(600_000);                       // includes a real local-model call (F05)
  await page.context().clearCookies();
  await page.goto("/startup");
  await expect(page.getByRole("heading", { name: "VC-OS for founders" })).toBeVisible();
  await page.getByRole("button", { name: "Create an account" }).click();

  // Keycloak's own registration page (startup client); the form has no tenant field
  await page.waitForURL(/\/realms\/vc-os\//);
  await page.fill("#email", email);
  await page.fill("#firstName", "Ada");
  await page.fill("#lastName", "Founder");
  await page.fill("#password", password);
  await page.fill("#password-confirm", password);
  await page.getByRole("button", { name: /register/i }).click();
  await expect(page.getByText(/verify your email/i).first()).toBeVisible();

  // the real e-mail → verification → back in the founder app, still without a workspace
  await page.goto(await mailpitLink(email));
  await page.waitForURL(/localhost:3001\/startup\/onboarding/, { timeout: 60_000 });
  await expect(page.getByRole("heading", { name: "Create your startup workspace" })).toBeVisible();

  // the same account in the VC app (VC client, single sign-on): an explanation, not an empty failing app
  await page.goto("/dashboard");
  await expect(page.getByRole("alert").filter({ hasText: "This account has no VC-OS workspace" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Pipeline Startups")).toHaveCount(0);                        // dashboard not shown
  await page.getByRole("link", { name: "Open the founder app" }).click();
  await page.waitForURL(/localhost:3001\/startup\/onboarding/, { timeout: 60_000 });
  await expect(page.getByRole("heading", { name: "Create your startup workspace" })).toBeVisible();

  await page.getByLabel(/Company name/).fill(company);
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Accept both documents" })).toBeVisible();
  for (const box of await page.getByRole("checkbox").all()) await box.check();
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: company })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("role: admin")).toBeVisible();
  // founder navigation only
  await expect(page.getByRole("navigation").getByRole("link", { name: "Documents", exact: true })).toHaveAttribute("href", "/startup/documents");
  await expect(page.getByRole("navigation").getByRole("link", { name: "Pipeline" })).toHaveCount(0);

  const tenant = sql(`SELECT subject_tenant_id FROM platform_tenants WHERE display_name='${company}'`);
  expect(tenant).toMatch(/^startup-sandbox:[0-9a-f]{32}$/);
  expect(sql(`SELECT count(*) FROM consent_records WHERE tenant_id='${tenant}'`)).toBe("2");

  // upload: a text file is refused, a PDF is stored and listed
  await page.getByRole("navigation").getByRole("link", { name: "Documents", exact: true }).click();
  await page.setInputFiles("#document-file", { name: `notes-${run}.txt`, mimeType: "text/plain", buffer: Buffer.from("notes") });
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Upload a PDF" })).toBeVisible();
  await page.setInputFiles("#document-file", { name: `deck-${run}.pdf`, mimeType: "application/pdf",
    buffer: simplePdf(`${company} pitch deck. ARR 1.2M USD, 12 employees.`) });
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText("Stored and indexed")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("cannot be changed or deleted")).toBeVisible();
  await expect(page.getByRole("list", { name: "Documents" })).toContainText(`deck-${run}.pdf`);
  expect(sql(`SELECT tenant_id FROM raw_documents WHERE source_ref='deck-${run}.pdf'`)).toBe(tenant);

  // F05 feedback on the founder's own deck. The workspace uses self-hosted models only, so no paid API is
  // called; the gateway either refuses (local model measured below the floor) or generates with it.
  sql(`UPDATE tenant_settings SET ai_policy='self_hosted_only' WHERE tenant_id='${tenant}'`);
  await page.getByRole("navigation").getByRole("link", { name: "Feedback" }).click();
  await expect(page.getByRole("heading", { name: "Feedback", level: 1 })).toBeVisible();
  await expect(page.getByText(/No feedback yet/)).toBeVisible();
  await page.getByRole("button", { name: "Get improvement feedback" }).click();
  if (localModelMeetsImprovementFloor()) {
    await expect(page.getByRole("heading", { level: 2 })).toContainText("Improvement feedback", { timeout: 300_000 });
    await expect(page.getByText(/not an investment decision/)).toBeVisible();
    expect(sql(`SELECT count(*) FROM memos WHERE tenant_id='${tenant}' AND kind='improvement'`)).toBe("1");
  } else {
    // filter: Next.js also renders an (empty) route-announcer element with role="alert"
    const refusal = page.getByRole("alert").filter({ hasText: "Nothing was sent to any model" });
    await expect(refusal).toBeVisible({ timeout: 120_000 });
    await expect(refusal).toContainText("self-hosted models");
    expect(sql(`SELECT count(*) FROM memos WHERE tenant_id='${tenant}'`)).toBe("0");
  }

  // F06: the review was reserved through the real IAM quota API (founder's token) and released or committed
  const used = localModelMeetsImprovementFloor() ? 1 : 0;
  expect(sql(`SELECT count(*) FROM quota_reservations WHERE tenant_id='${tenant}' AND status='${used ? "committed" : "released"}'`)).toBe("1");
  await page.reload();
  await expect(page.getByTestId("reviews-left")).toContainText(`${3 - used} of 3 reviews left in the last 30 days`);
  await page.getByRole("navigation").getByRole("link", { name: "Plan" }).click();
  await expect(page.getByRole("heading", { name: "Plan", level: 1 })).toBeVisible();
  await expect(page.getByTestId("quota-line")).toContainText(`${used} of 3 feedback reviews used in the last 30 days`);
  await expect(page.getByText("Your plan")).toBeVisible();                         // Free
  await expect(page.getByText("Not available yet")).toHaveCount(2);                 // owner has not set Pro/Launch limits
  await expect(page.getByRole("button", { name: /Upgrade/ })).toHaveCount(0);
});

/** Mirrors the gateway (shared/llm/policy.py): the local model is used when it is unmeasured for the task
 *  (provisional) or measured at or above the routing floor (config/llm); otherwise the request is refused. */
function localModelMeetsImprovementFloor(): boolean {
  const root = path.resolve(__dirname, "../..");
  // normalise Windows line endings: the files may be checked out with CRLF (bug found 2026-11-26)
  const models = readFileSync(path.join(root, "config/llm/models.yaml"), "utf-8").replace(/\r\n/g, "\n");
  const policy = readFileSync(path.join(root, "config/llm/routing-policy.yaml"), "utf-8").replace(/\r\n/g, "\n");
  const llama = models.split(/\n  - key: /).find((block) => block.startsWith('"ollama:llama3.2"')) ?? "";
  const measured = /\n {6}improvement_memo:\n {8}score: ([0-9.]+)/.exec(llama);
  const floor = /\n {2}improvement_memo: ([0-9.]+)/.exec(policy);
  if (!measured) return true;
  return !!floor && Number(measured[1]) >= Number(floor[1]);
}

test("a VC user never sees the founder's workspace or documents (R-TEN-07)", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/documents");
  await expect(page.getByRole("heading", { name: "Documents", exact: true })).toBeVisible();
  await expect(page.getByText(`deck-${run}.pdf`)).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Workspace settings" })).toHaveCount(0);   // analyst
  await expect(page.getByRole("link", { name: "Documents" })).toHaveAttribute("href", "/documents");
});

test("an unverified registration has no access and no workspace", async ({ page }) => {
  const other = `pending-${run}@e2e.example`;
  await page.context().clearCookies();
  await page.goto("/startup");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.waitForURL(/\/realms\/vc-os\//);
  await page.fill("#email", other);
  await page.fill("#firstName", "Pending");
  await page.fill("#lastName", "User");
  await page.fill("#password", password);
  await page.fill("#password-confirm", password);
  await page.getByRole("button", { name: /register/i }).click();
  await expect(page.getByText(/verify your email/i).first()).toBeVisible();
  await page.goto("/startup");                                  // not verified: still signed out / no workspace
  await expect(page.getByRole("heading", { name: "VC-OS for founders" })).toBeVisible();
  expect(await mailpitSubjects(other)).not.toHaveLength(0);
  await removeUserByEmail(other);
});
