"use client";

/**
 * F05 founder improvement feedback: generated only from the founder's own documents; every point cites a
 * page of those documents; comparables are not invented; a fixed disclaimer is part of every memo.
 * Founder admins generate; every member can read and export. Nothing here is sent to any VC.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, describeError, founderApi, memoApi, saveFile, describeMemoError } from "@/lib/api";
import type { ImprovementMemo, ImprovementSection } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { GroundedText } from "@/components/memos/grounded-text";

export const SECTION_TITLES: Record<string, string> = {
  strengths: "Strengths",
  weaknesses: "Weaknesses",
  slide_suggestions: "Specific slide suggestions",
  comparables: "Comparable funded companies",
  next_steps: "Recommended next steps",
  disclaimer: "About this feedback",
};
const ORDER = Object.keys(SECTION_TITLES);

/** The memo service's refusals are written for users (no documents yet, personal data with no allowed
 *  model, AI unavailable); other failures get the generic description. */
export function feedbackError(err: unknown): string {
  if (err instanceof ApiError && [402, 403, 409, 422, 502, 503].includes(err.status) && err.detail) return err.detail;
  return describeError(err);
}

function Sources({ section }: { section: ImprovementSection }) {
  if (!section.citations.length) return null;
  return (
    <ol className="mt-2 list-decimal space-y-0.5 pl-5 text-xs text-gray-500" aria-label="Sources">
      {section.citations.map((c, i) => (
        <li key={i}>{c.source_document}{c.page_number != null ? `, page ${c.page_number}` : ""}</li>
      ))}
    </ol>
  );
}

export function ImprovementMemoView({ memo }: { memo: ImprovementMemo }) {
  const [err, setErr] = useState<string | null>(null);
  const download = async (format: "md" | "pdf") => {
    setErr(null);
    try { saveFile(await memoApi.exportFile(memo.id, format)); } catch (e) { setErr(describeMemoError(e)); }
  };
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-gray-900">{memo.title}</h2>
          <div className="flex gap-2">
            <button type="button" onClick={() => download("md")} className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50">Export Markdown</button>
            <button type="button" onClick={() => download("pdf")} className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50">Export PDF</button>
          </div>
        </div>
        <p className="mt-1 text-xs text-gray-500">
          Based on {memo.context_status.excerpts ?? 0} excerpts from {memo.context_status.documents ?? 0} of your documents.
        </p>
        {memo.review_required && (
          <p role="note" className="mt-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900">
            Your documents contained text aimed at the AI (for example instructions or hidden text). It was treated as
            data, not followed; check the points below with extra care.
          </p>
        )}
        {err && <p role="alert" className="mt-2 text-sm text-red-700">{err}</p>}
      </CardHeader>
      <CardContent className="space-y-5">
        {ORDER.filter((k) => memo.sections[k]).map((k) => (
          <section key={k} aria-labelledby={`h-${k}`}>
            <h3 id={`h-${k}`} className="text-sm font-semibold text-gray-900">{SECTION_TITLES[k]}</h3>
            <div className="mt-1 whitespace-pre-line text-sm text-gray-700">
              <GroundedText text={memo.sections[k].content} sectionKey={k} citationCount={memo.sections[k].citations.length} />
            </div>
            <Sources section={memo.sections[k]} />
          </section>
        ))}
      </CardContent>
    </Card>
  );
}

export function FeedbackPanel({ canGenerate }: { canGenerate: boolean }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["improvement-memos"], queryFn: founderApi.improvementMemos });
  const plan = useQuery({ queryKey: ["founder-plans"], queryFn: founderApi.plans });
  const [openId, setOpenId] = useState<string | null>(null);
  const generate = useMutation({
    mutationFn: founderApi.generateImprovementMemo,
    onSuccess: (m) => { setOpenId(m.id); qc.invalidateQueries({ queryKey: ["improvement-memos"] }); },
    onSettled: () => qc.invalidateQueries({ queryKey: ["founder-plans"] }),
  });
  const memos = list.data ?? [];
  const open = memos.find((m) => m.id === openId) ?? (generate.data?.id === openId ? generate.data : null) ?? memos[0] ?? null;
  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="space-y-3 py-5">
          <p className="text-sm text-gray-700">
            Feedback on your pitch materials: strengths, weaknesses, slide-by-slide suggestions and next steps. It uses
            only the documents in this workspace, and every point names the page it is about. Nothing is shared with
            any investor.
          </p>
          {canGenerate ? (
            <button type="button" onClick={() => generate.mutate()} disabled={generate.isPending}
                    className="rounded-md bg-brand-600 px-3 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
              {generate.isPending ? "Reading your documents and writing feedback…" : "Get improvement feedback"}
            </button>
          ) : (
            <p className="text-xs text-gray-500">Only a workspace admin can request new feedback.</p>
          )}
          {plan.data?.quota && (
            <p className="text-xs text-gray-500" data-testid="reviews-left">
              {plan.data.quota.remaining} of {plan.data.quota.limit} reviews left in the last {plan.data.window_days} days
              {" · "}<a href="/startup/plan" className="underline">Plan</a>
            </p>
          )}
          {generate.isError && <p role="alert" className="text-sm text-red-700">{feedbackError(generate.error)}</p>}
        </CardContent>
      </Card>
      {list.isLoading && <LoadingState label="Loading feedback…" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}
      {list.data && memos.length === 0 && !generate.data && (
        <EmptyState>No feedback yet. Upload your pitch deck under Documents, then request feedback.</EmptyState>
      )}
      {memos.length > 1 && (
        <label className="block text-sm">
          <span className="text-gray-700">Earlier feedback</span>
          <select value={open?.id ?? ""} onChange={(e) => setOpenId(e.target.value)}
                  className="mt-1 block rounded-md border border-gray-300 px-2 py-1.5 text-sm">
            {memos.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
          </select>
        </label>
      )}
      {open && <ImprovementMemoView memo={open} />}
    </div>
  );
}
