import { describe, expect, it } from "vitest";
import { canDecide, decisionLabels, labelCode, reviewItemCodes } from "./guardrails";

describe("labelCode", () => {
  it("labels every code format the services emit", () => {
    expect(labelCode("ssn", 2)).toEqual({ code: "ssn", label: "US Social Security number", tone: "danger", count: 2 });
    expect(labelCode("hidden_text:no_contrast").label).toMatch(/no visible contrast/);
    expect(labelCode("hidden_text:no_contrast").tone).toBe("warning");
    expect(labelCode("hidden_injection:override_instructions").label).toBe("In hidden text: Tries to override the AI's instructions");
    expect(labelCode("injection:addressed_to_ai").label).toBe("Addressed to the AI reviewer");
    expect(labelCode("grounding:unsupported_sentences:3").label).toBe("3 statement(s) not supported by the sources");
    expect(labelCode("pii:redacted_email").label).toMatch(/email address/);
    expect(labelCode("tenant:foreign_canary_in_context").tone).toBe("danger");
  });

  it("never hides an unknown code", () => {
    expect(labelCode("brand_new_code").label).toBe("brand new code");
    expect(labelCode("hidden_text:new_kind").label).toBe("new kind");
  });
});

describe("reviewItemCodes", () => {
  it("reads quarantine counts and guard-review code lists", () => {
    expect(reviewItemCodes({ codes: { ssn: 2, phi: 1 } }).map((c) => [c.label, c.count])).toEqual([
      ["US Social Security number", 2], ["Health information (PHI)", 1]]);
    expect(reviewItemCodes({ codes: ["hidden_text:tiny_font"] })[0].label).toMatch(/smaller than 2 pt/);
    expect(reviewItemCodes(null)).toEqual([]);
  });
});

describe("decisions", () => {
  it("names quarantine and hidden-text decisions by what they do", () => {
    expect(decisionLabels("document_quarantine", "raw_document")).toMatchObject({ approve: "Release masked copy", reject: "Keep quarantined" });
    expect(decisionLabels("guard_review", "raw_document").approve).toBe("Accept document");
    expect(decisionLabels("guard_review", "memo").approve).toBe("Accept result");
    expect(decisionLabels("investment_decision", "startup")).toMatchObject({ approve: "Approve", reject: "Reject" });
  });

  it("mirrors the approval service's role rule", () => {
    const quarantine = { assigned_roles: ["admin"] };
    expect(canDecide(quarantine, ["analyst"])).toBe(false);
    expect(canDecide(quarantine, ["admin"])).toBe(true);
    expect(canDecide({ assigned_roles: ["partner", "admin"] }, ["partner"])).toBe(true);
    expect(canDecide({ assigned_roles: [] }, [])).toBe(true);
  });
});
