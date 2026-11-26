"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { approvalApi } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { ReviewItemCard } from "@/components/approvals/review-item-card";

const TABS = [
  { status: "pending", label: "Pending" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
];

function Queue({ status }: { status: string }) {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["queue", status],
    queryFn: () => approvalApi.queue(status),
  });
  if (isLoading) return <LoadingState label="Loading the approval queue…" />;
  if (isError) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!data || data.length === 0) return <EmptyState>No {status} items.</EmptyState>;
  return (
    <div className="space-y-4">
      {data.map((item) => <ReviewItemCard key={item.id} item={item} />)}
    </div>
  );
}

export default function ApprovalsPage() {
  const [status, setStatus] = useState("pending");
  return (
    <RequireRole>
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Approval Queue</h1>
        <div role="tablist" aria-label="Review status" className="flex gap-2">
          {TABS.map((t) => (
            <button
              key={t.status}
              role="tab"
              aria-selected={status === t.status}
              onClick={() => setStatus(t.status)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${status === t.status ? "bg-brand-50 text-brand-700" : "text-gray-600 hover:bg-gray-100"}`}
            >
              {t.label}
            </button>
          ))}
        </div>
        <Queue status={status} />
      </div>
    </RequireRole>
  );
}
