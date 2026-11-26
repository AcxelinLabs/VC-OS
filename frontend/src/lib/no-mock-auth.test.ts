/**
 * F04-NR-06: no build of the VC-OS frontend may contain a development mock-user / auth-bypass path.
 * Until 2026-11-19 development builds injected a mock admin ("dev-tenant") instead of signing in.
 * This scans every shipped source file (tests excluded) for the known bypass patterns.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const SRC = path.resolve(__dirname, "..");
const PATTERNS = [/dev-tenant/i, /mock[\s_-]?user/i, /MOCK_AUTH/, /skip[\s_-]?auth/i, /bypass[\s_-]?auth/i,
                  /NODE_ENV\s*===?\s*["']development["'][^\n]*(user|auth|token)/i];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return files(full);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.(ts|tsx)$/.test(name) ? [full] : [];
  });
}

/** Removes block and line comments, leaving string literals (which may contain "//") intact. */
function stripComments(src: string): string {
  return src.replace(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,
                     (match, literal) => literal ?? "");
}

describe("no mock authentication in shipped code (F04-NR-06)", () => {
  it("contains none of the known bypass patterns", () => {
    // comments may document the removed mock (auth.tsx does); only code counts, in every file
    const hits = files(SRC).flatMap((file) => {
      const code = stripComments(readFileSync(file, "utf-8"));
      return PATTERNS.filter((p) => p.test(code)).map((p) => `${path.relative(SRC, file)}: ${p}`);
    });
    expect(hits).toEqual([]);
  });

  it("the comment stripper keeps code and drops comments", () => {
    expect(stripComments('/* dev-tenant */ const a = "x"; // mock user')).not.toMatch(/dev-tenant|mock/);
    expect(stripComments('const t = "dev-tenant";')).toMatch(/dev-tenant/);
    expect(stripComments('const u = "http://x"; // c')).toMatch(/http:\/\/x/);
  });

  it("signs in with Keycloak in every environment", () => {
    const auth = readFileSync(path.join(SRC, "lib", "auth.tsx"), "utf-8");
    expect(auth).toMatch(/keycloak-js/);
    expect(auth).not.toMatch(/setUser\(\s*\{\s*sub:\s*["']/);          // no hard-coded user object
  });
});
