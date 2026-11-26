/**
 * F02-T09 memo grounding UI on the real memo service (GET /v1/memos/{id}, RLS, real token).
 * The memo row is seeded in Postgres: generating one calls a paid model (paused until deployment).
 */
import { expect, test } from "@playwright/test";
import { signIn, sql, TENANT, uuid } from "./helpers";

const memoId = uuid();
const foreignMemoId = uuid();
const startupId = uuid();
const SECTIONS = {
  traction: {
    content:
      "## Traction\n\n- **ARR:** $4.2M at end of 2025 [1]\n- Churn fell to 3% in 2025 [2]\n" +
      "- Grew 121% year over year [unsupported]\n\nWe view retention as a strength.",
    citations: [
      { claim: "ARR: $4.2M at end of 2025", source_document: "board-update-q4.pdf", source_chunk_id: "h1", page_number: 1, confidence: 1 },
      { claim: "Churn fell to 3% in 2025", source_document: "customer-review.pdf", source_chunk_id: "h4", page_number: 4, confidence: 1 },
    ],
    unsupported: ["Grew 121% year over year"],
  },
};

function insertMemo(id: string, tenant: string) {
  const sections = JSON.stringify(SECTIONS).replace(/'/g, "''");
  sql(`INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version,
        review_required, guard_flags_json, context_status_json)
       VALUES ('${id}', '${tenant}', '${startupId}', 'Investment Memo - UI Test ${id.slice(0, 6)}', 'draft',
        '${sections}'::json, 'e2e', 1, true,
        '["injection:addressed_to_ai","grounding:unsupported_sentences:1"]'::json,
        '{"rag":"ok","screening":"unavailable","financial":"not_found","market":"ok"}'::json)`);
}

test.beforeAll(() => {
  insertMemo(memoId, TENANT);
  insertMemo(foreignMemoId, "fund-other");
});
test.afterAll(() => sql(`DELETE FROM memos WHERE id IN ('${memoId}', '${foreignMemoId}')`));

test("citations link to their sources, unsupported statements are labelled, review flags are explained", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", `/memos/${memoId}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Investment Memo - UI Test/);
  const source1 = page.getByRole("link", { name: "Source 1" });
  await expect(source1).toHaveAttribute("href", "#cite-traction-1");
  await expect(page.locator("#cite-traction-1")).toContainText("board-update-q4.pdf");
  await expect(page.locator("#cite-traction-2")).toContainText("p.4");
  await expect(page.getByTestId("unsupported-label")).toHaveCount(1);
  await expect(page.getByText("1 statement not supported by the sources")).toBeVisible();
  await expect(page.getByText("Needs human review")).toBeVisible();
  await expect(page.getByText("Addressed to the AI reviewer")).toBeVisible();
  await expect(page.getByText(/screening \(unavailable\)/)).toBeVisible();
  await source1.click();
  await expect(page).toHaveURL(/#cite-traction-1$/);

  await page.goto("/memos");
  const card = page.getByRole("link").filter({ hasText: "UI Test" }).first();
  await expect(card).toContainText("1 unsupported statement");
  await expect(card).toContainText("Needs review");
});

test("another workspace's memo is not shown (tenant isolation, real RLS)", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", `/memos/${foreignMemoId}`);
  await expect(page.getByRole("alert").filter({ hasText: "Not found" })).toBeVisible();   // (Next.js adds its own empty route-announcer alert)
});
