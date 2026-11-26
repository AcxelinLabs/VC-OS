import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "founder-token") }));

import { FeedbackPanel, ImprovementMemoView, feedbackError } from "./feedback";
import { ApiError } from "@/lib/api";
import type { ImprovementMemo } from "@/types";

const wrap = (ui: ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });
// the Feedback page also reads the plan's review allowance (F06)
const PLANS = { current: "free", window_days: 30, plans: [], quota: { used: 1, limit: 3, remaining: 2, resets_at: null } };
const plansOr = (url: string, other: unknown) => new Response(JSON.stringify(url.includes("/v1/billing/plans") ? PLANS : other));

const MEMO: ImprovementMemo = {
  id: "m1", title: "Improvement feedback — 2026-11-23 18:00 UTC", kind: "improvement", status: "draft",
  created_at: "2026-11-23T18:00:00Z", review_required: false, guard_flags: [], current_version: 1,
  context_status: { rag: "ok", excerpts: 5, documents: 1 },
  sections: {
    strengths: { content: "- Clear traction: $310K ARR. [1]", unsupported: [],
                 citations: [{ claim: "x", source_document: "deck.pdf", source_chunk_id: "c3", page_number: 3 }] },
    slide_suggestions: { content: "- Slide/page 5: Break down the use of funds. [1]", unsupported: [],
                         citations: [{ claim: "y", source_document: "deck.pdf", source_chunk_id: "c5", page_number: 5 }] },
    comparables: { content: "Comparable funded companies are not available yet.", citations: [], unsupported: [] },
    disclaimer: { content: "This is automated feedback … not an investment decision.", citations: [], unsupported: [] },
  },
};

describe("founder feedback (F05)", () => {
  it("shows the sections in order with page sources and the disclaimer", () => {
    wrap(<ImprovementMemoView memo={MEMO} />);
    const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(headings).toEqual(["Strengths", "Specific slide suggestions", "Comparable funded companies", "About this feedback"]);
    expect(screen.getAllByText("deck.pdf, page 3")).toHaveLength(1);
    expect(screen.getByText(/Slide\/page 5: Break down the use of funds/)).toBeInTheDocument();
    expect(screen.getByText(/not an investment decision/)).toBeInTheDocument();
    expect(screen.getByText(/Based on 5 excerpts from 1 of your documents/)).toBeInTheDocument();
  });

  it("generates for admins and explains a refusal in the service's words", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (init?.method === "POST")
        return new Response(JSON.stringify({ detail: "The content contains personal data, which may only be processed by self-hosted models, and none meets the quality required for this task. Nothing was sent to any model." }), { status: 403 });
      return plansOr(url, []);
    }));
    wrap(<FeedbackPanel canGenerate />);
    expect(await screen.findByText(/No feedback yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Get improvement feedback" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was sent to any model.");
    const post = calls.find((c) => c.init?.method === "POST")!;
    expect(post.url).toBe("/svc/memo/v1/improvement-memos");
  });

  it("shows the new memo after a successful generation", async () => {
    let created = false;
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init?: RequestInit) => {
      if (init?.method === "POST") { created = true; return new Response(JSON.stringify(MEMO), { status: 201 }); }
      return plansOr(_url, created ? [MEMO] : []);
    }));
    wrap(<FeedbackPanel canGenerate />);
    await userEvent.click(await screen.findByRole("button", { name: "Get improvement feedback" }));
    await waitFor(() => expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("Improvement feedback"));
  });

  it("does not offer generation to non-admin members", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => plansOr(url, [MEMO])));
    wrap(<FeedbackPanel canGenerate={false} />);
    expect(await screen.findByText(/Only a workspace admin can request new feedback/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Get improvement feedback" })).toBeNull();
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent("Improvement feedback");
  });

  it("uses the service's message only for refusals written for users", () => {
    expect(feedbackError(new ApiError(409, "Upload your pitch deck or other documents first."))).toMatch(/Upload your pitch deck/);
    expect(feedbackError(new ApiError(500, "Traceback (most recent call last)"))).not.toMatch(/Traceback/);
  });
});
