"use client";

/**
 * F06 founder plan page: current plan, reviews used in the rolling window, and upgrades through
 * Stripe's hosted Checkout (VC-OS never sees card data). A plan whose limits the owner has not set is
 * shown but cannot be bought.
 */
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, describeError, founderApi } from "@/lib/api";
import type { FounderPlan, FounderPlans } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/shared/states";

export function priceLabel(p: FounderPlan): string {
  if (p.mode === "free" || p.amount_usd == null) return "Free";
  return `$${p.amount_usd}${p.mode === "subscription" ? " per month" : " one-time"}`;
}

export function quotaLine(q: FounderPlans["quota"], windowDays: number): string {
  const reset = q.resets_at ? ` The oldest one stops counting on ${new Date(q.resets_at).toLocaleDateString()}.` : "";
  return `${q.used} of ${q.limit} feedback reviews used in the last ${windowDays} days.${reset}`;
}

function checkoutError(err: unknown): string {
  if (err instanceof ApiError && [403, 409, 503].includes(err.status) && err.detail) return err.detail;
  return describeError(err);
}

export function PlanPanel({ canBuy, returned }: { canBuy: boolean; returned?: string | null }) {
  const q = useQuery({ queryKey: ["founder-plans"], queryFn: founderApi.plans });
  const [chosen, setChosen] = useState<string | null>(null);
  const buy = useMutation({
    mutationFn: (plan: "pro" | "launch") => founderApi.checkout(plan),
    onSuccess: ({ url }) => { window.location.assign(url); },          // Stripe-hosted page
  });
  if (q.isLoading) return <LoadingState label="Loading your plan…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data!;
  return (
    <div className="space-y-6">
      {returned === "success" && (
        <p role="status" className="rounded-md bg-green-50 p-3 text-sm text-green-800">
          Payment received by Stripe. Your plan changes as soon as Stripe confirms it (usually within a minute) — reload
          this page to see it.
        </p>
      )}
      {returned === "cancelled" && (
        <p role="status" className="rounded-md bg-gray-50 p-3 text-sm text-gray-700">Checkout was cancelled; nothing was charged.</p>
      )}
      <Card>
        <CardContent className="space-y-1 py-5">
          <p className="text-sm text-gray-500">Current plan</p>
          <p className="text-xl font-semibold text-gray-900">{data.plans.find((p) => p.key === data.current)?.title ?? data.current}</p>
          <p className="text-sm text-gray-700" data-testid="quota-line">{quotaLine(data.quota, data.window_days)}</p>
        </CardContent>
      </Card>
      <div className="grid gap-4 sm:grid-cols-3">
        {data.plans.map((p) => (
          <Card key={p.key}>
            <CardHeader><h2 className="text-base font-semibold text-gray-900">{p.title}</h2></CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p className="text-gray-900">{priceLabel(p)}</p>
              <p className="text-gray-600">{p.limit == null ? "Review allowance not set yet" : `${p.limit} feedback reviews per ${data.window_days} days`}</p>
              {p.key === data.current ? <p className="text-xs font-medium text-green-700">Your plan</p>
                : p.mode === "free" ? null
                : !p.purchasable ? <p className="text-xs text-gray-500">Not available yet</p>
                : canBuy ? (
                  <button type="button" disabled={buy.isPending}
                          onClick={() => { setChosen(p.key); buy.mutate(p.key as "pro" | "launch"); }}
                          className="rounded-md bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-700 disabled:opacity-50">
                    {buy.isPending && chosen === p.key ? "Opening secure checkout…" : `Upgrade to ${p.title}`}
                  </button>
                ) : <p className="text-xs text-gray-500">Ask a workspace admin to upgrade.</p>}
            </CardContent>
          </Card>
        ))}
      </div>
      {buy.isError && <p role="alert" className="text-sm text-red-700">{checkoutError(buy.error)}</p>}
      <p className="text-xs text-gray-500">Payments are handled on Stripe&apos;s secure page; VC-OS never receives your card details.</p>
    </div>
  );
}
