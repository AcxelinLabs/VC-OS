"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { memoApi } from "@/lib/api";
import { labelCode } from "@/lib/guardrails";
import type { Memo } from "@/types";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { CodeBadges } from "@/components/shared/code-badges";
import { MemoSectionCard } from "@/components/memos/memo-section-card";
import { MemoApprovalPanel } from "@/components/memos/memo-approval-panel";

const REC: Record<string, string> = {
  advance: "bg-green-50 text-green-700",
  watch: "bg-amber-50 text-amber-800",
  pass: "bg-red-50 text-red-700",
};

function MemoView({ memo }: { memo: Memo }) {
  const flags = memo.guard_flags.map((f) => labelCode(f));
  const unavailable = Object.entries(memo.context_status || {}).filter(([, s]) => s !== "ok");
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">{memo.title}</h1>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {memo.recommendation && <Badge className={REC[memo.recommendation] || "bg-gray-100"}>Recommendation: {memo.recommendation}</Badge>}
          <span className="text-sm text-gray-500">Version {memo.current_version} · {new Date(memo.created_at).toLocaleString()}</span>
        </div>
      </div>

      <MemoApprovalPanel memo={memo} />

      {memo.review_required && (
        <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-4">
          <p className="font-medium text-amber-900">Needs human review</p>
          <p className="mt-1 text-sm text-amber-800">The AI guardrails flagged this memo. Check the points below before relying on it.</p>
          {flags.length > 0 && <CodeBadges codes={flags} className="mt-2" />}
        </div>
      )}
      {unavailable.length > 0 && (
        <p className="text-sm text-gray-500">
          Not available when this memo was written: {unavailable.map(([source, s]) => `${source} (${s.replace(/_/g, " ")})`).join(", ")}.
        </p>
      )}

      {Object.entries(memo.sections).map(([name, section]) => <MemoSectionCard key={name} name={name} section={section} />)}
    </div>
  );
}

export default function MemoDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ["memo", id], queryFn: () => memoApi.get(id) });
  return (
    <RequireRole>
      {isLoading ? <LoadingState label="Loading memo…" />
        : isError ? <ErrorState error={error} onRetry={() => refetch()} />
        : data ? <MemoView memo={data} /> : null}
    </RequireRole>
  );
}
