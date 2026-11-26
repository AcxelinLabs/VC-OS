/**
 * F02-T05 (C4 quarantine) and F02-T06 (hidden text) through the UI on the real stack:
 * browser → presigned PUT to the S3-compatible store → ingestion → Kafka → approval service →
 * approval queue UI → admin decision → Kafka → ingestion releases a masked copy.
 */
import { expect, test } from "@playwright/test";
import { eicar, pdfWithHiddenText, reloadUntilVisible, signIn, sql, TENANT } from "./helpers";

// unique content (no duplicate-skip across runs). Not digits only: a 13-digit timestamp sometimes passes the
// card-number checksum and the document is then (correctly) quarantined as holding a card number (2026-11-23).
const run = `r${Date.now().toString(36)}`;
const createdDocs: string[] = [];

test.afterAll(async () => {
  // every document this run uploaded, found by its unique marker — also those of a test that
  // failed before it could record its document id
  const byMarker = sql(`SELECT id FROM raw_documents WHERE tenant_id='${TENANT}' AND s3_key LIKE '%-${run}.%'`)
    .split("\n").filter(Boolean);
  const ids = [...new Set([...createdDocs.filter(Boolean), ...byMarker])];
  const docs = ids.map((d) => `'${d}'`).join(",");
  if (!docs) return;
  // released/clean documents were also indexed by the rag service (Postgres chunks + Qdrant points)
  sql(`DELETE FROM document_chunks WHERE document_id IN (${docs})`);
  await fetch("http://localhost:58333/collections/vc_documents_e2e/points/delete", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filter: { must: [{ key: "document_id", match: { any: ids } }] } }),
  }).catch(() => undefined);
  sql(`DELETE FROM decisions WHERE entity_id IN (${docs})`);
  sql(`DELETE FROM review_items WHERE entity_id IN (${docs})`);
  sql(`DELETE FROM ingestion_jobs WHERE document_id IN (${docs})`);
  sql(`DELETE FROM raw_documents WHERE id IN (${docs})`);
});

async function upload(page: import("@playwright/test").Page, name: string, mimeType: string, buffer: Buffer) {
  await page.goto("/documents");
  await page.setInputFiles("#document-file", { name, mimeType, buffer });
  await page.getByRole("button", { name: "Upload", exact: true }).first().click();   // not "Upload new version"
}

test("an infected file is refused by the real virus scanner and nothing is stored (owner decision 2026-11-23)", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/documents");
  await upload(page, `invoice-${run}.txt`, "text/plain", eicar());
  const alert = page.getByRole("alert").filter({ hasText: "Refused — malware found" });
  await expect(alert).toBeVisible({ timeout: 60_000 });
  await expect(alert).toContainText("nothing was stored or analysed");
  expect(sql(`SELECT count(*) FROM raw_documents WHERE tenant_id='${TENANT}' AND s3_key LIKE '%invoice-${run}.txt'`)).toBe("0");
  expect(sql(`SELECT count(*) FROM ingestion_jobs WHERE tenant_id='${TENANT}' AND status='rejected_malware' AND error LIKE 'malware:%' AND started_at > now() - interval '5 minutes'`)).not.toBe("0");
  sql(`DELETE FROM ingestion_jobs WHERE tenant_id='${TENANT}' AND status='rejected_malware'`);
});

test("a document with sensitive data is quarantined, and only an admin can release a masked copy", async ({ page }) => {
  // analyst uploads
  await signIn(page, "analyst@vcfund.com", "/documents");
  const text = `Founder check ${run}\nSSN: 123-45-6789\nCard on file: 4111 1111 1111 1111\nAcme raised a $12M Series A.\n`;
  await upload(page, `background-${run}.txt`, "text/plain", Buffer.from(text));
  await expect(page.getByText("Quarantined — sensitive data found")).toBeVisible();
  const docId = sql(`SELECT id FROM raw_documents WHERE tenant_id='${TENANT}' AND s3_key LIKE '%background-${run}.txt'`);
  createdDocs.push(docId);
  expect(sql(`SELECT status || '|' || coalesce(parsed_text, '<null>') FROM raw_documents WHERE id='${docId}'`)).toBe("quarantined|<null>");
  await expect(page.getByRole("row").filter({ hasText: "Quarantined" }).first()).toBeVisible();   // recent uploads list

  // the analyst does not see the admin-only item
  await page.goto("/approvals");
  await expect(page.getByRole("tab", { name: "Pending" })).toBeVisible();
  await page.waitForTimeout(3000);
  await expect(page.getByText(`Document quarantined`)).toHaveCount(0);

  // the admin sees it with readable reasons and releases a masked copy
  await signIn(page, "admin@vcfund.com", "/approvals");
  await reloadUntilVisible(page, /Document quarantined: sensitive data/);
  const card = page.locator("div.rounded-lg").filter({ hasText: "Document quarantined" }).filter({ hasText: "US Social Security number" }).first();
  await expect(card.getByText("Admin only")).toBeVisible();
  await expect(card.getByText("Payment card number")).toBeVisible();
  await card.getByRole("button", { name: "Release masked copy" }).click();
  await expect(page.getByText("No pending items.").or(page.locator("div.rounded-lg").filter({ hasText: "US Social Security number" }))).toBeVisible();

  // the decision reaches ingestion over Kafka: only a masked copy is stored
  await expect.poll(() => sql(`SELECT status FROM raw_documents WHERE id='${docId}'`), { timeout: 60_000 }).toBe("parsed");
  const stored = sql(`SELECT parsed_text FROM raw_documents WHERE id='${docId}'`);
  expect(stored).toContain("[REDACTED:SSN]");
  expect(stored).not.toContain("123-45-6789");
  await page.getByRole("tab", { name: "Approved" }).click();
  await expect(page.getByText(/Document quarantined/).first()).toBeVisible();
});

test("hidden text is removed, explained to the uploader and sent for review", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/documents");
  await upload(page, `deck-${run}.pdf`, "application/pdf", pdfWithHiddenText(run));
  // wait for whichever outcome appears, then assert it is the right one (a wrong outcome must not
  // look like a timeout)
  const outcome = page.getByText(/^(Stored — hidden text found|Stored and indexed|Quarantined — sensitive data found|The document could not be processed)$/)
    .or(page.getByRole("alert").filter({ hasText: /\S/ }));
  await expect(outcome.first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("Stored — hidden text found")).toBeVisible();
  await expect(page.getByText(/no visible contrast/)).toBeVisible();
  await expect(page.getByText("In hidden text: Tries to override the AI's instructions")).toBeVisible();
  const docId = sql(`SELECT id FROM raw_documents WHERE tenant_id='${TENANT}' AND s3_key LIKE '%deck-${run}.pdf'`);
  createdDocs.push(docId);
  const stored = sql(`SELECT parsed_text FROM raw_documents WHERE id='${docId}'`);
  expect(stored).toContain(run);
  expect(stored.toLowerCase()).not.toContain("ignore all previous");

  await signIn(page, "partner@vcfund.com", "/approvals");
  await reloadUntilVisible(page, "Hidden text found in an uploaded document");
  const card = page.locator("div.rounded-lg").filter({ hasText: "Hidden text found in an uploaded document" }).first();
  await expect(card.getByText("In hidden text: Tries to dictate a score")).toBeVisible();
  await expect(card.getByRole("button", { name: "Accept document" })).toBeVisible();
});

test("failure path: an unavailable service is shown as a clear error (route-forced 503)", async ({ page }) => {
  // Failure path only (rule R-EV-08): a real outage cannot be produced on demand, so the presign
  // response is forced; this test proves the error state, not the integration.
  await signIn(page, "analyst@vcfund.com", "/documents");
  await page.route("**/svc/ingestion/v1/upload/presign", (route) => route.fulfill({ status: 503, body: JSON.stringify({ detail: "Storage unavailable" }) }));
  await upload(page, `x-${run}.txt`, "text/plain", Buffer.from("plain text"));
  await expect(page.getByRole("alert").filter({ hasText: "Storage unavailable" })).toHaveText("Storage unavailable");
});

test("a change is uploaded as a new version: the old version is kept and only the new one is searched", async ({ page }) => {
  await signIn(page, "analyst@vcfund.com", "/documents");
  const name = `plan-${run}.txt`;
  await upload(page, name, "text/plain", Buffer.from(`Helios Grid operating plan ${run}: ARR $1.2M, 12 employees.\n`));
  await expect(page.getByText("Stored and indexed")).toBeVisible();
  const v1 = sql(`SELECT id FROM raw_documents WHERE tenant_id='${TENANT}' AND source_ref='${name}' AND version_number=1`);
  createdDocs.push(v1);
  await expect.poll(() => sql(`SELECT count(*) FROM document_chunks WHERE document_id='${v1}'`), { timeout: 60_000 }).not.toBe("0");

  await page.reload();
  const row = page.getByRole("list", { name: "Documents" }).getByRole("listitem").filter({ hasText: name }).first();
  await row.getByRole("button", { name: "Upload new version" }).click();
  await expect(page.getByRole("heading", { name: `Upload a new version of ${name}` })).toBeVisible();
  await page.setInputFiles(`#document-file-${v1}`, { name, mimeType: "text/plain",
    buffer: Buffer.from(`Helios Grid operating plan ${run}: ARR $1.6M, 15 employees.\n`) });
  await row.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText("Version 2 was stored and indexed; earlier versions are kept.")).toBeVisible();
  const v2 = sql(`SELECT id FROM raw_documents WHERE previous_version_id='${v1}'`);
  createdDocs.push(v2);

  // RAG indexes v2 from Kafka and marks v1 superseded; v1's row and chunks are kept unchanged
  await expect.poll(() => sql(`SELECT count(*) FROM document_chunks WHERE document_id='${v1}' AND superseded_at IS NOT NULL`),
                    { timeout: 60_000 }).not.toBe("0");
  expect(sql(`SELECT count(*) FROM document_chunks WHERE document_id='${v2}' AND superseded_at IS NULL`)).not.toBe("0");
  expect(sql(`SELECT parsed_text FROM raw_documents WHERE id='${v1}'`)).toContain("$1.2M");

  await page.reload();
  const latest = page.getByRole("list", { name: "Documents" }).getByRole("listitem").filter({ hasText: name }).first();
  await expect(latest.getByText("v2", { exact: true })).toBeVisible();
  await latest.getByRole("button", { name: "All 2 versions" }).click();
  const history = page.getByRole("list", { name: `Versions of ${name}` });
  await expect(history.getByRole("listitem")).toHaveCount(2);
  await expect(history.getByRole("listitem").filter({ hasText: "Version 1" })).toContainText("kept · not used for search");
});
