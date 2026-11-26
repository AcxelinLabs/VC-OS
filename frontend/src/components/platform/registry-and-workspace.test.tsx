/**
 * Gaps found 2026-11-23 while preparing docs/deployment/LOCAL_TESTING_GUIDE.md:
 *  - workspaces that exist only in Keycloak (seeded firms) were missing from the platform registry;
 *  - an account without a workspace saw an empty, failing VC app instead of an explanation.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

const auth = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "t"), useAuth: () => auth.value }));
const nav = vi.hoisted(() => ({ path: "/dashboard" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path, useRouter: () => ({ replace: vi.fn(), push: vi.fn() }) }));
const tenants = vi.fn();
const syncTenants = vi.fn();
vi.mock("@/lib/api", async (orig) => {
  const real = await orig<typeof import("@/lib/api")>();
  return { ...real, platformApi: { ...real.platformApi, tenants: () => tenants(), syncTenants: () => syncTenants(),
                                   usage: async () => ({ weeks: [], tenants: [], total_cost_usd: 0 }) } };
});

import { PlatformConsole, syncSummary } from "./platform-console";
import { WorkspaceGate } from "@/components/layout/workspace-gate";

const wrap = (ui: ReactNode) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
const tenant = (id: string, cls = "vc_firm") => ({ tenant_id: id, display_name: id, tenant_class: cls, plan: "standard",
                                                  status: "active", created_at: "2026-11-23T00:00:00Z", created_by: "p" });

describe("platform registry: existing tenants", () => {
  beforeEach(() => { tenants.mockReset(); syncTenants.mockReset(); });

  it("adds workspaces that have accounts and lists them afterwards", async () => {
    tenants.mockResolvedValueOnce([]).mockResolvedValue([tenant("fund-demo"), tenant("fund-other")]);
    syncTenants.mockResolvedValue({ added: [tenant("fund-demo"), tenant("fund-other")], already_registered: 0, skipped_invalid: 0 });
    wrap(<PlatformConsole canEdit />);
    expect(await screen.findByText("No tenants registered yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Find existing tenants" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Added 2 existing tenants: fund-demo, fund-other.");
    expect(syncTenants).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("table", { name: "Tenants" })).toHaveTextContent("fund-other");
  });

  it("says so when nothing is missing, and shows the service's error", async () => {
    expect(syncSummary({ added: [], already_registered: 3, skipped_invalid: 0 })).toMatch(/No missing tenants/);
    expect(syncSummary({ added: [tenant("startup-sandbox:x", "startup")], already_registered: 0, skipped_invalid: 0 }))
      .toMatch(/^Added 1 existing tenant: startup-sandbox:x\./);
    tenants.mockResolvedValue([]);
    const { ApiError } = await import("@/lib/api");
    syncTenants.mockRejectedValue(new ApiError(503, "The identity service is unavailable."));
    wrap(<PlatformConsole canEdit />);
    await userEvent.click(await screen.findByRole("button", { name: "Find existing tenants" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The identity service is unavailable.");
  });

  it("is not offered to read-only platform viewers", async () => {
    tenants.mockResolvedValue([]);
    wrap(<PlatformConsole canEdit={false} />);
    await screen.findByText("No tenants registered yet.");
    expect(screen.queryByRole("button", { name: "Find existing tenants" })).toBeNull();
  });
});

describe("account without a workspace", () => {
  const user = (tenant_id: string) => ({ sub: "s", email: "x@y.co", name: "X", tenant_id, roles: [] });

  it("gets an explanation in the VC app instead of the page, with the founder app and sign-out", async () => {
    const logout = vi.fn();
    auth.value = { status: "authenticated", user: user(""), logout };
    nav.path = "/dashboard";
    render(<WorkspaceGate><p>dashboard content</p></WorkspaceGate>);
    expect(screen.getByRole("alert")).toHaveTextContent("This account has no VC-OS workspace");
    expect(screen.queryByText("dashboard content")).toBeNull();
    expect(screen.getByRole("link", { name: "Open the founder app" })).toHaveAttribute("href", "/startup");
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(logout).toHaveBeenCalled();
  });

  it("does not interfere with the founder app (onboarding) or with users who have a workspace", () => {
    auth.value = { status: "authenticated", user: user(""), logout: vi.fn() };
    nav.path = "/startup/onboarding";
    const { unmount } = render(<WorkspaceGate><p>onboarding</p></WorkspaceGate>);
    expect(screen.getByText("onboarding")).toBeInTheDocument();
    unmount();
    auth.value = { status: "authenticated", user: user("fund-demo"), logout: vi.fn() };
    nav.path = "/dashboard";
    render(<WorkspaceGate><p>dashboard content</p></WorkspaceGate>);
    expect(screen.getByText("dashboard content")).toBeInTheDocument();
  });
});
