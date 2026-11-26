"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { memoApi } from "@/lib/api";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { memoStatusLabel } from "@/components/memos/memo-approval-panel";

export default function MemosPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ["memos"], queryFn: () => memoApi.list() });
  return (
    <RequireRole>
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">IC Memos</h1>
        {isLoading ? <LoadingState label="Loading memos…" />
          : isError ? <ErrorState error={error} onRetry={() => refetch()} />
          : !data || data.length === 0 ? <EmptyState>No memos yet. Generate one from a startup&apos;s page.</EmptyState>
          : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {data.map((memo) => {
                const sections = Object.values(memo.sections || {});
                const unsupported = sections.reduce((n, s) => n + (s.unsupported?.length || 0), 0);
                return (
                  <Link key={memo.id} href={`/memos/${memo.id}`}>
                    <Card className="h-full cursor-pointer transition-shadow hover:shadow-md">
                      <CardContent>
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="font-semibold text-gray-900">{memo.title}</h3>
                          <Badge className={memoStatusLabel(memo.status).cls}>{memoStatusLabel(memo.status).label}</Badge>
                        </div>
                        <p className="mt-1 text-sm text-gray-500">{new Date(memo.created_at).toLocaleDateString()}</p>
                        <p className="mt-2 text-xs text-gray-500">
                          {sections.length} sections
                          {unsupported > 0 ? ` · ${unsupported} unsupported statement${unsupported > 1 ? "s" : ""}` : ""}
                        </p>
                        {memo.review_required && <Badge className="mt-2 bg-amber-50 text-amber-800">Needs review</Badge>}
                      </CardContent>
                    </Card>
                  </Link>
                );
              })}
            </div>
          )}
      </div>
    </RequireRole>
  );
}
