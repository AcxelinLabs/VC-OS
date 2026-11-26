"use client";

/**
 * The workspace's documents, newest version of each, with version history and "Upload a new
 * version" (F30-T14). Documents are never edited in place: a change is a new version and earlier
 * versions stay readable. Startup workspaces are add-only (owner decision D7): no document can be
 * deleted or replaced in place there, which the page says.
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { documentApi } from "@/lib/api";
import type { DocumentInfo } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { UploadPanel } from "@/components/documents/upload-panel";

const STATUS: Record<string, { label: string; cls: string }> = {
  parsed: { label: "Stored", cls: "bg-green-50 text-green-700" },   // parsed + sent for indexing
  quarantined: { label: "Quarantined", cls: "bg-red-50 text-red-700" },
  pending: { label: "Queued", cls: "bg-gray-100 text-gray-600" },
};

function Versions({ doc }: { doc: DocumentInfo }) {
  const q = useQuery({ queryKey: ["documents", "versions", doc.id], queryFn: () => documentApi.versions(doc.id) });
  if (q.isLoading) return <LoadingState label="Loading versions…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  return (
    <ol aria-label={`Versions of ${doc.file_name}`} className="mt-2 space-y-1 text-xs text-gray-600">
      {(q.data || []).map((v) => (
        <li key={v.id} className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-gray-800">Version {v.version_number}</span>
          <span>{new Date(v.created_at).toLocaleString()}</span>
          <span className="text-gray-500">{v.file_name}</span>
          {v.has_newer_version
            ? <Badge className="bg-gray-100 text-gray-600">kept · not used for search</Badge>
            : <Badge className="bg-green-50 text-green-700">current</Badge>}
        </li>
      ))}
    </ol>
  );
}

function Row({ doc, founder }: { doc: DocumentInfo; founder: boolean }) {
  const [open, setOpen] = useState(false);
  const [replacing, setReplacing] = useState(false);
  const s = STATUS[doc.status] || { label: doc.status, cls: "bg-gray-100 text-gray-600" };
  return (
    <li className="border-t border-gray-100 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium text-gray-900">{doc.file_name}</span>
        <Badge className="bg-gray-100 text-gray-700">v{doc.version_number}</Badge>
        <Badge className={s.cls}>{s.label}</Badge>
        <span className="text-xs text-gray-500">{doc.doc_type.replace(/_/g, " ")} · {new Date(doc.created_at).toLocaleDateString()}</span>
        <span className="ml-auto flex gap-2">
          {doc.version_number > 1 && (
            <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
                    className="rounded-md border border-gray-300 px-2.5 py-1 text-xs text-gray-700 hover:bg-gray-50">
              {open ? "Hide versions" : `All ${doc.version_number} versions`}
            </button>
          )}
          {doc.doc_type !== "fund_policy" && (
            <button onClick={() => setReplacing((r) => !r)} aria-expanded={replacing}
                    className="rounded-md border border-gray-300 px-2.5 py-1 text-xs text-gray-700 hover:bg-gray-50">
              {replacing ? "Close" : "Upload new version"}
            </button>
          )}
        </span>
      </div>
      {open && <Versions doc={doc} />}
      {replacing && (
        <div className="mt-3">
          {/* stays open after the upload so the outcome (stored, quarantined, duplicate…) can be read */}
          <UploadPanel replaces={doc} founder={founder} />
        </div>
      )}
    </li>
  );
}

export function DocumentList() {
  const q = useQuery({ queryKey: ["documents"], queryFn: () => documentApi.list(1) });
  if (q.isLoading) return <LoadingState label="Loading documents…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data!;
  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold text-gray-900">Documents ({data.total})</h2>
        <p className="mt-1 text-sm text-gray-500">
          {data.add_only
            ? "Documents in a startup workspace are kept as they were evaluated: they cannot be changed or deleted. To update one, upload a new version."
            : "A change to a document is uploaded as a new version; earlier versions are kept unchanged and search uses the newest."}
        </p>
      </CardHeader>
      <CardContent>
        {data.items.length === 0 ? <EmptyState>No documents yet.</EmptyState> : (
          // keyed by document FAMILY: after a new version the row (and its upload outcome) stays mounted
          <ul aria-label="Documents">{data.items.map((d) => <Row key={d.version_root_id ?? d.id} doc={d} founder={data.add_only} />)}</ul>
        )}
      </CardContent>
    </Card>
  );
}
