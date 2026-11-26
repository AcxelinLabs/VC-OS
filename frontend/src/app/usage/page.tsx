"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { usageApi } from "@/lib/api";
import { ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { UsageReport } from "@/components/usage/usage-report";

const RANGES = [4, 12, 26, 52];

function Report() {
  const [weeks, setWeeks] = useState(12);
  const q = useQuery({ queryKey: ["usage", weeks], queryFn: () => usageApi.weekly(weeks) });
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-gray-900">AI usage &amp; cost</h1>
        <label className="flex items-center gap-2 text-sm text-gray-600">
          Period
          <select value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}
                  className="rounded-md border border-gray-300 px-2 py-1 text-sm">
            {RANGES.map((n) => <option key={n} value={n}>Last {n} weeks</option>)}
          </select>
        </label>
      </div>
      {q.isLoading && <LoadingState label="Loading usage…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && <UsageReport report={q.data} />}
    </div>
  );
}

export default function UsagePage() {
  return (
    <RequireRole roles={["admin"]} need="admin">
      <Report />
    </RequireRole>
  );
}
