/**
 * F07 memo approval and export, end to end on the real stack: Keycloak sign-in, memo service →
 * vc.approval.requested (real Kafka) → approval service creates the publish_memo item → partner
 * decides in the queue → vc.approval.decided → memo service applies it → IAM notifies the author.
 * Exports are real files from the memo service (Markdown, PDF via ReportLab).
 * The memo row is seeded in Postgres: generating one calls a paid model (paused until deployment).
 */
import { expect, test, type Browser, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { reloadUntilVisible, signIn, sql, TENANT, uuid } from "./helpers";

const memoId = uuid();
const title = `Investment memo - Approval E2E ${memoId.slice(0, 6)}`;
const SECTIONS = {
  executive_summary: {
    content: "Helios Grid reached $1.2M ARR in 2025 [1].",
    citations: [{ claim: "Helios Grid reached $1.2M ARR in 2025", source_document: "board-update.pdf", source_chunk_id: "c1",
                  page_number: 2, confidence: 1, source_document_id: null, source_deleted: false }],
    unsupported: [],
  },
};

test.beforeAll(() => {
  const sections = JSON.stringify(SECTIONS).replace(/'/g, "''");
  sql(`INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version,
        review_required, guard_flags_json, context_status_json, recommendation)
       VALUES ('${memoId}', '${TENANT}', '${uuid()}', '${title}', 'draft', '${sections}'::json, 'e2e', 1, false,
        '[]'::json, '{}'::json, 'advance')`);
  sql(`INSERT INTO memo_versions (id, tenant_id, memo_id, version_number, sections_json, changed_by, change_summary)
       VALUES ('${uuid()}', '${TENANT}', '${memoId}', 1, '${sections}'::json, 'e2e', 'generated')`);
});
test.afterAll(() => {
  sql(`DELETE FROM decisions WHERE entity_id = '${memoId}'`);
  sql(`DELETE FROM review_items WHERE entity_id = '${memoId}'`);
  sql(`DELETE FROM notifications WHERE entity_id = '${memoId}'`);
  sql(`DELETE FROM memos WHERE id = '${memoId}'`);
});

async function as(browser: Browser, user: string, path: string): Promise<Page> {
  const page = await (await browser.newContext({ acceptDownloads: true })).newPage();
  await signIn(page, user, path);
  return page;
}

async function decide(browser: Browser, button: "Approve memo" | "Return to draft", comment: string) {
  const partner = await as(browser, "partner@vcfund.com", "/approvals");
  await reloadUntilVisible(partner, `Approve memo: ${title}`);
  const card = partner.locator("div").filter({ hasText: `Approve memo: ${title}` }).filter({ has: partner.getByRole("button", { name: button }) }).last();
  await expect(card.getByRole("link", { name: "Read the memo before deciding" })).toHaveAttribute("href", `/memos/${memoId}`);
  await card.getByLabel("Comment").fill(comment);
  await card.getByRole("button", { name: button }).click();
  await expect(partner.getByText(`Approve memo: ${title}`)).toHaveCount(0);
  await partner.context().close();
}

test("submit → partner returns it with a reason → resubmit → approve → locked, author notified, exports", async ({ browser }) => {
  test.setTimeout(240_000);
  const analyst = await as(browser, "analyst@vcfund.com", `/memos/${memoId}`);
  await expect(analyst.getByRole("heading", { level: 1 })).toHaveText(title);
  await expect(analyst.getByText("Draft version 1, not submitted for approval yet.")).toBeVisible();
  await analyst.getByRole("button", { name: "Submit for approval" }).click();
  await expect(analyst.getByText("Waiting for approval", { exact: true })).toBeVisible();
  await expect(analyst.getByRole("button", { name: "Submit for approval" })).toHaveCount(0);

  // an analyst cannot decide: the item is visible only to partners/admins
  await decide(browser, "Return to draft", "Add the cap table before IC.");
  await reloadUntilVisible(analyst, "Returned to draft");
  await expect(analyst.getByRole("note")).toContainText("Reviewer's comment: “Add the cap table before IC.”");

  // the author's in-app notification links to the memo (F07-NR-11)
  await analyst.goto("/notifications");
  const returned = analyst.getByRole("link", { name: /A memo you submitted was returned to draft/ }).first();
  await expect(returned).toHaveAttribute("href", `/memos/${memoId}`);

  await analyst.goto(`/memos/${memoId}`);
  await analyst.getByRole("button", { name: "Submit for approval" }).click();
  await expect(analyst.getByText("Waiting for approval", { exact: true })).toBeVisible();
  await decide(browser, "Approve memo", "Good to go.");
  await reloadUntilVisible(analyst, /Version 1 was approved on/);
  await expect(analyst.getByText("Approved", { exact: true })).toBeVisible();
  await expect(analyst.getByRole("button", { name: "Start a new draft" })).toBeVisible();

  // exports: real files with status, citations and the workspace footer
  const [md] = await Promise.all([analyst.waitForEvent("download"), analyst.getByRole("button", { name: "Export Markdown" }).click()]);
  expect(md.suggestedFilename()).toMatch(/-v1\.md$/);
  const text = readFileSync(await md.path(), "utf-8");
  expect(text).toContain(`# ${title}`);
  expect(text).toMatch(/\*\*Status:\*\* Approved — version 1, approved by user /);
  expect(text).toContain('1. board-update.pdf, p. 2 — for: "Helios Grid reached $1.2M ARR in 2025"');
  expect(text).toContain(`Confidential — workspace ${TENANT}.`);
  const [pdf] = await Promise.all([analyst.waitForEvent("download"), analyst.getByRole("button", { name: "Export PDF" }).click()]);
  expect(pdf.suggestedFilename()).toMatch(/-v1\.pdf$/);
  expect(readFileSync(await pdf.path()).subarray(0, 5).toString()).toBe("%PDF-");

  // new draft: version 2 is editable, version 1 stays the approved, exportable version
  await analyst.getByRole("button", { name: "Start a new draft" }).click();
  await expect(analyst.getByText("Draft version 2. Version 1 remains the approved version.")).toBeVisible();
  const [old] = await Promise.all([analyst.waitForEvent("download"),
    analyst.getByRole("button", { name: "Export approved version 1 (PDF)" }).click()]);
  expect(old.suggestedFilename()).toMatch(/-v1\.pdf$/);
  await analyst.context().close();
});

// Cross-tenant export (404) is proven on real Postgres in services/memo/tests/integration/test_memo_approval_db.py.
test("another workspace cannot open the memo (real RLS)", async ({ browser }) => {
  const other = await as(browser, "analyst@otherfund.com", `/memos/${memoId}`);
  await expect(other.getByRole("alert").filter({ hasText: "Not found" })).toBeVisible();
  await other.context().close();
});
