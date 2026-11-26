/**
 * Workspace class helpers (pure; no React, no auth state). The services decide the class from the
 * verified token — these only choose what the UI shows. Prefix: shared/auth/jwt_policy.py SANDBOX_PREFIX.
 */
export const SANDBOX_PREFIX = "startup-sandbox:";

/** A startup (founder) workspace. */
export function isStartupWorkspace(tenantId?: string | null): boolean {
  return !!tenantId && tenantId.startsWith(SANDBOX_PREFIX);
}

/** True on the founder app's pages (/startup…), which sign in with the founder client (F04). */
export function isFounderApp(pathname?: string): boolean {
  const path = pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return path === "/startup" || path.startsWith("/startup/");
}
