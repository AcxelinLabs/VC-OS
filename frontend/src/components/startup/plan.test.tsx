import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "founder-token") }));

import { PlanPanel, priceLabel, quotaLine } from "./plan";
import type { FounderPlans } from "@/types";

const wrap = (ui: ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const PLANS: FounderPlans = {
  current: "free", window_days: 30,
  quota: { used: 2, limit: 3, remaining: 1, resets_at: "2026-12-20T10:00:00Z" },
  plans: [
    { key: "free", title: "Free", mode: "free", amount_usd: null, limit: 3, purchasable: false },
    { key: "pro", title: "Pro", mode: "subscription", amount_usd: 49, limit: 30, purchasable: true },
    { key: "launch", title: "Launch", mode: "one_time", amount_usd: 199, limit: null, purchasable: false },
  ],
};

describe("founder plan (F06)", () => {
  it("shows the plan, the rolling-window usage and which plans can be bought", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(PLANS))));
    wrap(<PlanPanel canBuy />);
    expect(await screen.findByTestId("quota-line")).toHaveTextContent("2 of 3 feedback reviews used in the last 30 days.");
    expect(screen.getByText("$49 per month")).toBeInTheDocument();
    expect(screen.getByText("$199 one-time")).toBeInTheDocument();
    expect(screen.getByText("Your plan")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upgrade to Pro" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Upgrade to Launch" })).toBeNull();   // limits not set by the owner
    expect(screen.getByText("Not available yet")).toBeInTheDocument();
    expect(screen.getByText(/never receives your card details/)).toBeInTheDocument();
  });

  it("sends an admin to Stripe's hosted checkout and explains a refusal", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (init?.method === "POST")
        return new Response(JSON.stringify({ detail: "Payments are not set up on this VC-OS installation yet." }), { status: 503 });
      return new Response(JSON.stringify(PLANS));
    }));
    wrap(<PlanPanel canBuy />);
    await userEvent.click(await screen.findByRole("button", { name: "Upgrade to Pro" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Payments are not set up");
    const post = calls.find((c) => c.init?.method === "POST")!;
    expect(post.url).toBe("/svc/iam/v1/billing/checkout");
    expect(JSON.parse(post.init!.body as string)).toEqual({ plan: "pro" });
  });

  it("does not let non-admin members buy, and reports the checkout result", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(PLANS))));
    wrap(<PlanPanel canBuy={false} returned="success" />);
    expect(await screen.findByText(/Payment received by Stripe/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Upgrade/ })).toBeNull();
    expect(screen.getAllByText("Ask a workspace admin to upgrade.")).toHaveLength(1);
  });

  it("formats prices and the quota line", () => {
    expect(priceLabel(PLANS.plans[0])).toBe("Free");
    expect(quotaLine({ used: 0, limit: 3, remaining: 3, resets_at: null }, 30)).toBe("0 of 3 feedback reviews used in the last 30 days.");
  });
});
