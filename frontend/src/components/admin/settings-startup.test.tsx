import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const auth = { tenant_id: "startup-sandbox:s1" };
vi.mock("@/lib/auth", () => ({
  getAccessToken: vi.fn(async () => "t"),
  useAuth: () => ({ status: "authenticated", user: { tenant_id: auth.tenant_id, roles: ["admin"] }, hasRole: () => true }),
}));

import { SettingsForm, isStartupWorkspace } from "./settings-form";

const SETTINGS = { ai_policy: "default", retention_days: 90, web_research_enabled: true, monthly_budget_usd: null,
                   version: 2, updated_by: null, updated_at: null };

function renderForm() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><SettingsForm /></QueryClientProvider>);
}

afterEach(() => { vi.unstubAllGlobals(); auth.tenant_id = "startup-sandbox:s1"; });

describe("retention in startup workspaces (F30-NR-22)", () => {
  it("recognises startup workspaces by their tenant id", () => {
    expect(isStartupWorkspace("startup-sandbox:abc")).toBe(true);
    expect(isStartupWorkspace("fund-demo")).toBe(false);
    expect(isStartupWorkspace(undefined)).toBe(false);
  });

  it("shows no retention input for a startup and never sends a retention period", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "PUT" ? { ...SETTINGS, retention_days: null, version: 3 } : SETTINGS),
                   { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    renderForm();
    expect(await screen.findByRole("note")).toHaveTextContent("materials used in an evaluation cannot be deleted");
    expect(screen.queryByText("Data retention (days)")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => (i as RequestInit)?.method === "PUT")).toBe(true));
    const put = fetchMock.mock.calls.find(([, i]) => (i as RequestInit)?.method === "PUT")!;
    expect(JSON.parse((put[1] as RequestInit).body as string).retention_days).toBeNull();
  });

  it("keeps the retention input for a VC workspace and mentions that policies are kept", async () => {
    auth.tenant_id = "fund-demo";
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(SETTINGS), { status: 200 })));
    renderForm();
    expect(await screen.findByText("Data retention (days)")).toBeInTheDocument();
    expect(screen.getByText(/fund policy documents are never/)).toBeInTheDocument();
  });
});
