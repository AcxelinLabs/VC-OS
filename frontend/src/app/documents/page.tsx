"use client";

import { useQuery } from "@tanstack/react-query";
import { documentApi } from "@/lib/api";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { UploadPanel } from "@/components/documents/upload-panel";
import { DocumentList } from "@/components/documents/document-list";

const STATUS: Record<string, { label: string; cls: string }> = {
  completed: { label: "Indexed", cls: "bg-green-50 text-green-700" },
  quarantined: { label: "Quarantined", cls: "bg-red-50 text-red-700" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700" },
  publish_failed: { label: "Stored, not yet indexed", cls: "bg-amber-50 text-amber-800" },
  skipped_duplicate: { label: "Duplicate", cls: "bg-gray-100 text-gray-600" },
  running: { label: "Processing", cls: "bg-blue-50 text-blue-700" },
  pending: { label: "Queued", cls: "bg-gray-100 text-gray-600" },
};

function RecentJobs() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["ingestion-jobs"],
    queryFn: () => documentApi.jobs(1),
  });
  if (isLoading) return <LoadingState label="Loading recent uploads…" />;
  if (isError) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (!data || data.items.length === 0) return <EmptyState>No documents uploaded yet.</EmptyState>;
  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold text-gray-900">Recent uploads ({data.total})</h2>
      </CardHeader>
      <CardContent>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs uppercase text-gray-500">
              <th className="py-2">Uploaded</th>
              <th className="py-2">Status</th>
              <th className="py-2">Document</th>
              <th className="py-2">Note</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((job) => {
              const s = STATUS[job.status] || { label: job.status, cls: "bg-gray-100 text-gray-600" };
              return (
                <tr key={job.id} className="border-t border-gray-100">
                  <td className="py-2 text-gray-600">{new Date(job.created_at).toLocaleString()}</td>
                  <td className="py-2"><Badge className={s.cls}>{s.label}</Badge></td>
                  <td className="py-2 font-mono text-xs text-gray-500">{job.document_id?.slice(0, 8) || "—"}</td>
                  <td className="py-2 text-xs text-gray-500">
                    {job.status === "failed" ? "Processing failed" : job.error?.split(":")[0]?.replace(/_/g, " ") || ""}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

export default function DocumentsPage() {
  return (
    <RequireRole>
      <div className="mx-auto max-w-4xl space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Documents</h1>
        <UploadPanel />
        <DocumentList />
        <RecentJobs />
      </div>
    </RequireRole>
  );
}
