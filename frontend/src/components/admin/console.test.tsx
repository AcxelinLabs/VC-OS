import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "t"), useAuth: () => ({ status: "authenticated", user: null, hasRole: () => true }) }));
const list = vi.fn();
const markRead = vi.fn(async (_ids: string[] | null) => ({ marked: 1 }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), notificationApi: { list: () => list(), markRead: (ids: string[] | null) => markRead(ids) } }));

import { TemporaryPassword, validateNewUser } from "./user-management";
import { toDraft, validateSettings } from "./settings-form";
import { costByTenant, validateTenant } from "@/components/platform/platform-console";
import { NotificationList, timeAgo } from "@/components/notifications/notification-list";
import { NotificationBell } from "@/components/notifications/notification-bell";
import { visibleNav } from "@/components/layout/sidebar";
import { ApiError, consoleError } from "@/lib/api";

const wrap = (ui: ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

describe("user management", () => {
  it("validates a new user before calling the service", () => {
    expect(validateNewUser({ email: "x", first_name: "", last_name: "B", role: "" })).toEqual({
      email: expect.any(String), first_name: expect.any(String), role: expect.any(String) });
    expect(validateNewUser({ email: "a@b.co", first_name: "A", last_name: "B", role: "viewer" })).toEqual({});
  });

  it("shows the temporary password once with how to hand it over", async () => {
    const onDone = vi.fn();
    render(<TemporaryPassword onDone={onDone} created={{ user: { id: "1", email: "n@x.co", first_name: "N", last_name: "U", role: "viewer", enabled: true }, temporary_password: "Tmp-Pass#123abcd" }} />);
    expect(screen.getByTestId("temporary-password")).toHaveTextContent("Tmp-Pass#123abcd");
    expect(screen.getByText(/shown only now/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onDone).toHaveBeenCalled();
  });

  it("shows the service's reason for console conflicts", () => {
    expect(consoleError(new ApiError(409, "This is the workspace's only active admin."))).toBe("This is the workspace's only active admin.");
    expect(consoleError(new ApiError(500, "Traceback"))).toMatch(/HTTP 500/);
  });
});

describe("settings", () => {
  const base = { ai_policy: "default" as const, retention_days: null, web_research_enabled: true, monthly_budget_usd: 250, version: 3 };
  it("round-trips settings and validates ranges", () => {
    const d = toDraft(base);
    expect(validateSettings(d).body).toEqual({ ai_policy: "default", retention_days: null, web_research_enabled: true, monthly_budget_usd: 250 });
    expect(validateSettings({ ...d, retention_days: "10" }).errors.retention_days).toBeTruthy();
    expect(validateSettings({ ...d, monthly_budget_usd: "-5" }).errors.monthly_budget_usd).toBeTruthy();
    expect(validateSettings({ ...d, monthly_budget_usd: "" }).body?.monthly_budget_usd).toBeNull();
  });
});

describe("platform console", () => {
  it("validates new tenants (no platform tenant id, startup ids allowed)", () => {
    const ok = { tenant_id: "acme-capital", display_name: "Acme", plan: "standard", admin_email: "a@acme.co", admin_first_name: "A", admin_last_name: "B" };
    expect(validateTenant(ok)).toEqual({});
    expect(validateTenant({ ...ok, tenant_id: "startup-sandbox:s1" })).toEqual({});
    expect(validateTenant({ ...ok, tenant_id: "vcos-platform" }).tenant_id).toBeTruthy();
    expect(validateTenant({ ...ok, tenant_id: "Bad Id" }).tenant_id).toBeTruthy();
  });

  it("summarises cost per tenant from the latest weeks", () => {
    const wk = (w: string, t: number) => ({ week: w, commercial_llm_cost_usd: t, tool_cost_usd: 0, total_cost_usd: t, llm_calls: 1, tool_calls: 0 });
    expect(costByTenant({ weeks: ["W46", "W47"], current_week_in_progress: true, total_cost_usd: 3,
                          tenants: [{ tenant_id: "a", total_cost_usd: 3, weeks: [wk("W46", 1), wk("W47", 2)] }] }))
      .toEqual([{ tenant_id: "a", thisWeek: 2, lastWeek: 1, total: 3 }]);
  });
});

describe("navigation", () => {
  const roles = (...held: string[]) => (...want: string[]) => want.some((r) => held.includes(r));
  it("shows the platform console only to platform-tenant users with a platform role", () => {
    const platform = visibleNav({ tenant_id: "vcos-platform" }, roles("platform_admin")).map((i) => i.href);
    expect(platform).toEqual(["/platform", "/notifications"]);
    const admin = visibleNav({ tenant_id: "fund-a" }, roles("admin", "platform_admin")).map((i) => i.href);
    expect(admin).toContain("/admin/users");
    expect(admin).not.toContain("/platform");                                    // platform role in a tenant: nothing
    expect(visibleNav({ tenant_id: "fund-a" }, roles("analyst")).map((i) => i.href)).not.toContain("/admin/users");
  });
});

describe("notifications", () => {
  const n = (id: string, read: boolean) => ({ id, kind: "review_assigned", title: `Item ${id}`, link: "/approvals", created_at: new Date().toISOString(), read });

  it("marks unread items for sighted and screen-reader users", () => {
    render(<NotificationList items={[n("1", false), n("2", true)]} />);
    expect(screen.getByText("Item 1").textContent).toContain("(unread)");
    expect(screen.getByText("Item 2").textContent).not.toContain("(unread)");
    expect(timeAgo(new Date(Date.now() - 5 * 60_000).toISOString())).toBe("5 min ago");
  });

  it("the bell shows the unread count and marks all read", async () => {
    list.mockResolvedValue({ items: [n("1", false), n("2", false)], unread: 2 });
    wrap(<NotificationBell />);
    expect(await screen.findByTestId("unread-badge")).toHaveTextContent("2");
    await userEvent.click(screen.getByRole("button", { name: "Notifications, 2 unread" }));
    expect(screen.getByRole("dialog", { name: "Notifications" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    expect(markRead).toHaveBeenCalledWith(null);
  });
});
