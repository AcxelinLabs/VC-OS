"use client";

/**
 * F07 memo approval and export: lifecycle status, Submit for approval / Start a new draft, and
 * Markdown/PDF downloads. Decisions are made by partners/admins in the approval queue (one
 * approval system, F07-R-01); this panel only shows them.
 */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { describeMemoError, memoApi, saveFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Memo } from "@/types";
import { Badge } from "@/components/ui/badge";

const AUTHORS = ["analyst", "partner", "admin"];
const REVIEWERS = ["partner", "admin"];

const STATUS: Record<string, { label: string; cls: string }> = {
  draft: { label: "Draft", cls: "bg-gray-100 text-gray-700" },
  pending_approval: { label: "Waiting for approval", cls: "bg-amber-50 text-amber-800" },
  approved: { label: "Approved", cls: "bg-green-50 text-green-700" },
};

function when(iso?: string | null) {
  return iso ? new Date(iso).toLocaleString() : "";
}

export function memoStatusLabel(status: string) {
  return STATUS[status] || { label: status, cls: "bg-gray-100 text-gray-700" };
}

/** One sentence on where the memo stands (shown under the status badge). */
export function statusSentence(memo: Memo): string {
  if (memo.status === "approved")
    return `Version ${memo.approved_version} was approved on ${when(memo.approved_at)}. It can no longer be edited.`;
  if (memo.status === "pending_approval")
    return `Version ${memo.submitted_version} was submitted on ${when(memo.submitted_at)} and is waiting for a partner or admin.`;
  if (memo.approved_version)
    return `Draft version ${memo.current_version}. Version ${memo.approved_version} remains the approved version.`;
  return `Draft version ${memo.current_version}, not submitted for approval yet.`;
}

export function MemoApprovalPanel({ memo }: { memo: Memo }) {
  const qc = useQueryClient();
  const { user } = useAuth();
  const roles = user?.roles || [];
  const isAuthor = roles.some((r) => AUTHORS.includes(r));
  const isReviewer = roles.some((r) => REVIEWERS.includes(r));
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const onSaved = (updated: Memo) => {
    qc.setQueryData(["memo", memo.id], updated);
    qc.invalidateQueries({ queryKey: ["memos"] });
  };
  const submit = useMutation({ mutationFn: () => memoApi.submit(memo.id), onSuccess: onSaved });
  const newDraft = useMutation({ mutationFn: () => memoApi.newDraft(memo.id), onSuccess: onSaved });
  const busy = submit.isPending || newDraft.isPending;
  const actionError = submit.error || newDraft.error;

  async function download(format: "md" | "pdf", version?: number) {
    const key = `${format}-${version ?? "current"}`;
    setExporting(key);
    setExportError(null);
    try {
      saveFile(await memoApi.exportFile(memo.id, format, version));
    } catch (err) {
      setExportError(describeMemoError(err));
    } finally {
      setExporting(null);
    }
  }

  const status = memoStatusLabel(memo.status);
  const returned = memo.status === "draft" && memo.last_decision && memo.last_decision !== "approved";
  const olderApproved = memo.approved_version && memo.approved_version !== memo.current_version ? memo.approved_version : null;

  return (
    <section aria-label="Approval and export" className="rounded-md border border-gray-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-3">
        <Badge className={status.cls}>{status.label}</Badge>
        <p className="text-sm text-gray-600">{statusSentence(memo)}</p>
      </div>

      {returned && (
        <div role="note" className="mt-3 rounded-md border border-red-200 bg-red-50 p-3 text-sm">
          <p className="font-medium text-red-900">Returned to draft on {when(memo.last_decision_at)}</p>
          <p className="mt-1 text-red-800">
            {memo.last_decision_reason ? <>Reviewer&apos;s comment: “{memo.last_decision_reason}”</> : "The reviewer left no comment."}
          </p>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {memo.status === "draft" && isAuthor && (
          <button onClick={() => submit.mutate()} disabled={busy}
            className="rounded-md bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
            Submit for approval
          </button>
        )}
        {memo.status === "approved" && isAuthor && (
          <button onClick={() => newDraft.mutate()} disabled={busy}
            className="rounded-md border border-gray-300 px-4 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
            Start a new draft
          </button>
        )}
        {memo.status === "pending_approval" && isReviewer && (
          <Link href="/approvals" className="rounded-md border border-gray-300 px-4 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50">
            Decide in the approval queue
          </Link>
        )}
        <span className="mx-1 hidden h-5 w-px bg-gray-200 sm:inline-block" aria-hidden />
        <button onClick={() => download("md")} disabled={exporting !== null}
          className="rounded-md border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Export Markdown
        </button>
        <button onClick={() => download("pdf")} disabled={exporting !== null}
          className="rounded-md border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          Export PDF
        </button>
        {olderApproved && (
          <button onClick={() => download("pdf", olderApproved)} disabled={exporting !== null}
            className="rounded-md border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-50">
            Export approved version {olderApproved} (PDF)
          </button>
        )}
      </div>

      {busy && <p role="status" className="mt-2 text-xs text-gray-500">Saving…</p>}
      {exporting && <p role="status" className="mt-2 text-xs text-gray-500">Preparing the file…</p>}
      {actionError && <p role="alert" className="mt-2 text-sm text-red-700">{describeMemoError(actionError)}</p>}
      {exportError && <p role="alert" className="mt-2 text-sm text-red-700">{exportError}</p>}
      {!isAuthor && memo.status === "draft" && (
        <p className="mt-2 text-xs text-gray-500">Only analysts, partners and admins can submit memos for approval.</p>
      )}
    </section>
  );
}
