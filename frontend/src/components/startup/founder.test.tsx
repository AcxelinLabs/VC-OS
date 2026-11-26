import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

const auth = { login: vi.fn(), register: vi.fn(), refresh: vi.fn(async () => {}), logout: vi.fn() };
vi.mock("@/lib/auth", () => ({
  getAccessToken: vi.fn(async () => "founder-token"),
  useAuth: () => ({ status: "authenticated", user: null, ...auth, hasRole: () => true }),
}));
vi.mock("next/link", () => ({ default: ({ href, children, ...p }: any) => <a href={href} {...p}>{children}</a> }));

import { ConsentRenewal, DeleteWorkspace, FounderLanding, OnboardingForm } from "./founder";
import { visibleNav } from "@/components/layout/sidebar";
import { isFounderApp, isStartupWorkspace } from "@/lib/workspace";

const wrap = (ui: ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
const VERSIONS = { terms_version: "2026-11-23", data_notice_version: "2026-11-23.2" };

afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("founder app (F04)", () => {
  it("knows founder pages and startup workspaces", () => {
    expect(isFounderApp("/startup")).toBe(true);
    expect(isFounderApp("/startup/documents")).toBe(true);
    expect(isFounderApp("/startups")).toBe(false);          // the VC pipeline page
    expect(isStartupWorkspace("startup-sandbox:abc")).toBe(true);
    expect(isStartupWorkspace("fund-demo")).toBe(false);
  });

  it("shows founders only founder navigation, and nothing before onboarding", () => {
    const all = () => true;
    const founder = visibleNav({ tenant_id: "startup-sandbox:abc" }, all).map((i) => i.href);
    expect(founder).toEqual(["/startup", "/startup/documents", "/startup/feedback", "/startup/plan", "/startup/team", "/startup/settings"]);
    expect(visibleNav({ tenant_id: "" }, all)).toEqual([]);
    const vc = visibleNav({ tenant_id: "fund-demo" }, all).map((i) => i.href);
    expect(vc.some((h) => isFounderApp(h))).toBe(false);          // ("/startups" is the VC pipeline)
    expect(vc).toContain("/startups");
  });

  it("offers sign-up and sign-in on the landing page", async () => {
    render(<FounderLanding />);
    await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(auth.register).toHaveBeenCalledOnce();
    expect(auth.login).toHaveBeenCalledOnce();
  });

  it("creates the workspace only after both documents are accepted, then refreshes the token", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (url.endsWith("/consent-documents")) return new Response(JSON.stringify(VERSIONS));
      return new Response(JSON.stringify({ tenant_id: "startup-sandbox:x", display_name: "Helios Grid", role: "admin",
                                            consent_current: true, ...VERSIONS }), { status: 201 });
    }));
    const done = vi.fn();
    wrap(<OnboardingForm onDone={done} />);
    await userEvent.type(await screen.findByLabelText(/Company name/), "Helios Grid");
    await userEvent.click(screen.getByRole("button", { name: "Create workspace" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Accept both documents");
    expect(calls.some((c) => c.url.endsWith("/onboard"))).toBe(false);
    for (const box of screen.getAllByRole("checkbox")) await userEvent.click(box);
    await userEvent.click(screen.getByRole("button", { name: "Create workspace" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    const onboard = calls.find((c) => c.url.endsWith("/v1/startup/onboard"))!;
    expect(onboard.url).toBe("/svc/iam/v1/startup/onboard");
    expect(JSON.parse(onboard.init!.body as string)).toEqual({ company_name: "Helios Grid",
      accept_terms_version: "2026-11-23", accept_data_notice_version: "2026-11-23.2" });
    expect(auth.refresh).toHaveBeenCalled();                    // the new token carries the workspace
  });

  it("explains a refused onboarding (e.g. too many attempts)", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => url.endsWith("/consent-documents")
      ? new Response(JSON.stringify(VERSIONS))
      : new Response(JSON.stringify({ detail: "Too many attempts. Try again in an hour." }), { status: 429 })));
    wrap(<OnboardingForm onDone={vi.fn()} />);
    for (const box of await screen.findAllByRole("checkbox")) await userEvent.click(box);
    await userEvent.click(screen.getByRole("button", { name: "Create workspace" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("HTTP 429");
  });

  it("renews consent with the current versions", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ consent_current: true })));
    vi.stubGlobal("fetch", fetchMock);
    wrap(<ConsentRenewal />);
    const accept = screen.getByRole("button", { name: "Accept" });
    expect(accept).toBeDisabled();
    for (const box of screen.getAllByRole("checkbox")) await userEvent.click(box);
    await userEvent.click(accept);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/svc/iam/v1/startup/consent");
    expect(JSON.parse(init.body as string)).toEqual({ accept_terms_version: "2026-11-23", accept_data_notice_version: "2026-11-23.2" });
  });

  it("deletes the workspace only after DELETE is typed", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ status: "deleted", users_removed: 1 }), { status: 202 }));
    vi.stubGlobal("fetch", fetchMock);
    wrap(<DeleteWorkspace />);
    const button = screen.getByRole("button", { name: "Delete workspace" });
    expect(button).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Type DELETE to confirm"), "DELETE");
    await userEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent("The workspace was deleted");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/svc/iam/v1/startup/workspace/delete");
    expect(JSON.parse(init.body as string)).toEqual({ confirm: "DELETE" });
  });
});
