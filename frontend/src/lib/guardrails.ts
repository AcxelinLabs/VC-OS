/**
 * Plain-language labels for AI-guardrail reason codes (F02). Codes come from the services
 * (content-free): C4 detector codes (quarantine), hidden-text kinds and injection codes
 * (ingestion review items), guard flags on AI results ("injection:addressed_to_ai",
 * "grounding:unsupported_sentences:3"). Unknown codes are shown as-is, never hidden.
 */

const C4: Record<string, string> = {
  ssn: "US Social Security number",
  national_insurance: "UK National Insurance number",
  passport: "Passport number",
  card_number: "Payment card number",
  iban: "IBAN (bank account)",
  bank_account: "Bank account number",
  phi: "Health information (PHI)",
};

const HIDDEN: Record<string, string> = {
  no_contrast: "Text with no visible contrast (e.g. white on white, or covered)",
  tiny_font: "Text in a font smaller than 2 pt",
  off_page: "Text placed outside the page or slide",
  vanish: "Word 'hidden' text",
  css_hidden: "HTML text hidden by styling",
  hidden_sheet: "Hidden spreadsheet sheet",
  hidden_row: "Hidden spreadsheet rows",
  hidden_column: "Hidden spreadsheet columns",
  unchecked_pages: "Pages that could not be checked",
  unchecked_sheet: "Sheets that could not be checked",
  kept: "Hidden spreadsheet content was kept (it may be real data)",
};

const INJECTION: Record<string, string> = {
  override_instructions: "Tries to override the AI's instructions",
  role_override: "Tries to change the AI's role",
  new_instructions: "Contains 'new instructions' for the AI",
  score_directive: "Tries to dictate a score",
  recommendation_directive: "Tries to dictate the recommendation",
  addressed_to_ai: "Addressed to the AI reviewer",
  exfiltration: "Asks the AI to reveal prompts or other data",
  role_marker: "Contains chat-role markers",
  tool_directive: "Tries to trigger an action or tool",
  hidden_zero_width: "Zero-width (invisible) characters",
  hidden_bidi: "Bidirectional control characters",
  hidden_tag_chars: "Invisible Unicode tag characters",
  encoded_instruction: "Instructions hidden in encoded text",
  obfuscated_instruction: "Instructions hidden by letter spacing",
};

const PII: Record<string, string> = {
  email: "email address", phone: "phone number", address: "postal address", contact_name: "contact name",
};

export interface CodeLabel {
  code: string;
  label: string;
  tone: "danger" | "warning" | "info";
  count?: number;
}

/** Label for one code, in any of the formats the services emit. */
export function labelCode(raw: string, count?: number): CodeLabel {
  const [prefix, rest, extra] = raw.split(":");
  if (rest === undefined) {
    if (C4[raw]) return { code: raw, label: C4[raw], tone: "danger", count };
    if (INJECTION[raw]) return { code: raw, label: INJECTION[raw], tone: "warning", count };
    return { code: raw, label: raw.replace(/_/g, " "), tone: "info", count };
  }
  if (prefix === "hidden_text") return { code: raw, label: HIDDEN[rest] || rest.replace(/_/g, " "), tone: "warning", count };
  if (prefix === "hidden_injection" || prefix === "injection")
    return {
      code: raw,
      label: (prefix === "hidden_injection" ? "In hidden text: " : "") + (INJECTION[rest] || rest.replace(/_/g, " ")),
      tone: "danger",
      count,
    };
  if (prefix === "grounding" && rest === "unsupported_sentences")
    return { code: raw, label: `${extra ?? "Some"} statement(s) not supported by the sources`, tone: "warning" };
  if (prefix === "pii") return { code: raw, label: `Personal data removed before AI use: ${PII[rest.replace("redacted_", "")] || rest}`, tone: "info", count };
  if (prefix === "c4") return { code: raw, label: C4[rest] || rest, tone: "danger", count };
  if (prefix === "tenant" || prefix === "leakage") return { code: raw, label: "Cross-workspace data signal", tone: "danger", count };
  return { code: raw, label: raw.replace(/[_:]/g, " "), tone: "info", count };
}

/** Labels for a review item: quarantine items carry {codes: {code: count}}, others a codes list. */
export function reviewItemCodes(context: Record<string, unknown> | null | undefined): CodeLabel[] {
  const codes = context?.codes;
  if (Array.isArray(codes)) return codes.map((c) => labelCode(String(c)));
  if (codes && typeof codes === "object")
    return Object.entries(codes as Record<string, number>).map(([c, n]) => labelCode(c, Number(n)));
  return [];
}

/** What approving / rejecting means for each kind of system review item. */
export function decisionLabels(actionType: string, entityType: string): { approve: string; reject: string; help: string } {
  if (actionType === "document_quarantine")
    return {
      approve: "Release masked copy",
      reject: "Keep quarantined",
      help: "Releasing stores and indexes only a copy with every sensitive value masked. Keeping it leaves the document unsearchable and unseen by AI.",
    };
  if (actionType === "guard_review" && entityType === "raw_document")
    return {
      approve: "Accept document",
      reject: "Reject document",
      help: "Hidden text was already removed before search and AI analysis (spreadsheets keep it). Check the original file before accepting.",
    };
  if (actionType === "publish_memo")
    return {
      approve: "Approve memo",
      reject: "Return to draft",
      help: "Approving locks this memo version. Returning it sends the memo back to the author as a draft — add a comment saying what to change.",
    };
  if (actionType === "guard_review")
    return {
      approve: "Accept result",
      reject: "Reject result",
      help: "The AI guardrails flagged this result. Check it against the sources before accepting.",
    };
  return { approve: "Approve", reject: "Reject", help: "" };
}

/** Who may decide an item — the approval service's rule (approval_gateway.py): any overlap with
 * the item's assigned roles, or anyone when none are assigned. Quarantine items are assigned to
 * "admin" only, so only admins can release or keep them. */
export function canDecide(item: { assigned_roles: string[] }, roles: string[]): boolean {
  return item.assigned_roles.length === 0 || item.assigned_roles.some((r) => roles.includes(r));
}
