/**
 * The founder documents shown in the app must be the versions the server records (F04-NR-07):
 * shared/tenancy/consent.py is the source of truth. Terms approved by the owner 2026-11-23 (no draft
 * wording may remain); data notice 2026-11-23.2 describes the virus scan of every upload.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { DATA_NOTICE, LEGAL_NOTICE, TERMS } from "./legal";

const consentPy = readFileSync(path.resolve(__dirname, "../../../shared/tenancy/consent.py"), "utf-8");
const serverVersion = (name: string) => consentPy.match(new RegExp(`^${name}\\s*=\\s*"([^"]+)"`, "m"))?.[1];

describe("founder legal documents", () => {
  it("use exactly the versions the server accepts", () => {
    expect(TERMS.version).toBe(serverVersion("TERMS_VERSION"));
    expect(DATA_NOTICE.version).toBe(serverVersion("DATA_NOTICE_VERSION"));
  });

  it("carry no draft wording after the owner's approval", () => {
    const all = [TERMS.title, LEGAL_NOTICE, ...TERMS.sections.flatMap((s) => [s.heading, s.body])].join(" ");
    expect(all).not.toMatch(/draft|pending approval/i);
  });

  it("tell founders that every upload is virus-scanned", () => {
    const checks = DATA_NOTICE.sections.find((s) => s.heading === "Checks on upload")!.body;
    expect(checks).toMatch(/scanned for viruses/);
    expect(checks).toMatch(/not sent to any outside service/);
  });
});
