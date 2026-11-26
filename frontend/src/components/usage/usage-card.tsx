"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { describeError, usageApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { formatUsd, headline } from "./usage-format";

/** Dashboard card with the tenant's AI cost — admins only; for anyone else nothing is requested. */
export function UsageCard() {
  const { hasRole } = useAuth();
  const isAdmin = hasRole("admin");
  const q = useQuery({ queryKey: ["usage", 4], queryFn: () => usageApi.weekly(4), enabled: isAdmin });
  if (!isAdmin) return null;
  const { current, lastComplete } = headline(q.data?.weeks ?? []);
  return (
    <section aria-label="AI usage cost">
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">AI usage cost</h2>
          <Link href="/usage" className="text-sm text-brand-600 hover:underline">Details</Link>
        </div>
      </CardHeader>
      <CardContent>
        {q.isLoading && <p role="status" className="text-sm text-gray-500">Loading usage…</p>}
        {q.isError && <p role="alert" className="text-sm text-red-700">{describeError(q.error)}</p>}
        {q.data && (
          <dl className="grid grid-cols-2 gap-4">
            <div>
              <dt className="text-xs text-gray-500">This week so far</dt>
              <dd className="text-xl font-semibold text-gray-900">{formatUsd(current?.total_cost_usd ?? 0)}</dd>
            </div>
            <div>
              <dt className="text-xs text-gray-500">Last full week{lastComplete ? ` (${lastComplete.week})` : ""}</dt>
              <dd className="text-xl font-semibold text-gray-900">{formatUsd(lastComplete?.total_cost_usd ?? 0)}</dd>
            </div>
          </dl>
        )}
      </CardContent>
    </Card>
    </section>
  );
}
