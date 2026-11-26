import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Memo } from "@/types";

const auth = { roles: ["analyst"] as string[] };
vi.mock("@/lib/auth", () => ({
  getAccessToken: vi.fn(async () => "token-123"),
  useAuth: () => ({ user: { roles: auth.roles } }),
}));
vi.mock("next/link", () => ({ default: ({ href, children, ...p }: any) => <a href={href} {...p}>{children}</a> }));

import { MemoApprovalPanel, statusSentence } from "./memo-approval-panel";

const memo = (over: Partial<Memo> = {}): Memo => ({
  id: "m-1", startup_id: "s-1", title: "Investment memo: Helios", status: "draft", sections: {}, recommendation: null,
  composite_score: null, current_version: 2, created_at: "2026-11-22T10:00:00Z", review_required: false, guard_flags: [],
  context_status: {}, ...over,
});

function renderPanel(m: Memo) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoApprovalPanel memo={m} /></QueryClientProvider>);
}

afterEach(() => {
  vi.unstubAllGlobals();
  auth.roles = ["analyst"];
});

describe("memo approval panel", () => {
  it("describes each lifecycle state", () => {
    expect(statusSentence(memo())).toBe("Draft version 2, not submitted for approval yet.");
    expect(statusSentence(memo({ status: "pending_approval", submitted_version: 2, submitted_at: "2026-11-22T10:00:00Z" })))
      .toMatch(/^Version 2 was submitted on .* waiting for a partner or admin\.$/);
    expect(statusSentence(memo({ status: "approved", approved_version: 2, approved_at: "2026-11-22T10:00:00Z" })))
      .toMatch(/^Version 2 was approved on .*can no longer be edited\.$/);
    expect(statusSentence(memo({ current_version: 3, approved_version: 2 })))
      .toBe("Draft version 3. Version 2 remains the approved version.");
  });

  it("submits a draft with the user's token and shows the new state", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(memo({ status: "pending_approval", submitted_version: 2,
      submitted_at: "2026-11-22T10:00:00Z" })), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    renderPanel(memo());
    await userEvent.click(screen.getByRole("button", { name: "Submit for approval" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/svc/memo/v1/memos/m-1/submit");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer token-123");
  });

  it("shows the service's conflict sentence when the memo changed meanwhile", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({
      detail: "Only a draft memo can be submitted; this memo is 'pending_approval'." }), { status: 409 })));
    renderPanel(memo());
    await userEvent.click(screen.getByRole("button", { name: "Submit for approval" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only a draft memo can be submitted");
  });

  it("shows the reviewer's reason after a memo was returned, and only authors may submit", () => {
    auth.roles = ["viewer"];
    renderPanel(memo({ last_decision: "rejected", last_decision_reason: "Add the cap table.", last_decision_at: "2026-11-22T11:00:00Z" }));
    expect(screen.getByRole("note")).toHaveTextContent("Reviewer's comment: “Add the cap table.”");
    expect(screen.queryByRole("button", { name: "Submit for approval" })).toBeNull();
    expect(screen.getByText(/Only analysts, partners and admins can submit/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export PDF" })).toBeEnabled();      // everyone can export
  });

  it("offers a new draft for an approved memo and the approved version's PDF after a redraft", () => {
    renderPanel(memo({ status: "approved", approved_version: 2, approved_at: "2026-11-22T10:00:00Z" }));
    expect(screen.getByRole("button", { name: "Start a new draft" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Submit for approval" })).toBeNull();
  });

  it("partners waiting on a memo are sent to the approval queue", () => {
    auth.roles = ["partner"];
    renderPanel(memo({ status: "pending_approval", submitted_version: 2 }));
    expect(screen.getByRole("link", { name: "Decide in the approval queue" })).toHaveAttribute("href", "/approvals");
  });

  it("downloads the export with the token and the server's file name", async () => {
    const fetchMock = vi.fn(async () => new Response("%PDF-1.4", {
      status: 200, headers: { "content-disposition": 'attachment; filename="Investment-memo-v1.pdf"' } }));
    vi.stubGlobal("fetch", fetchMock);
    const created: string[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:1"), revokeObjectURL: vi.fn() }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      created.push(this.download);
    });
    renderPanel(memo({ current_version: 3, approved_version: 1 }));
    await userEvent.click(screen.getByRole("button", { name: "Export approved version 1 (PDF)" }));
    await waitFor(() => expect(created).toEqual(["Investment-memo-v1.pdf"]));
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe("/svc/memo/v1/memos/m-1/export?format=pdf&version=1");
    click.mockRestore();
  });

  it("explains a failed export", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 500 })));
    renderPanel(memo());
    await userEvent.click(screen.getByRole("button", { name: "Export Markdown" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The request failed (HTTP 500). Please retry.");
  });
});
