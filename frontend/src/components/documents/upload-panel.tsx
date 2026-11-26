"use client";

import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { describeError, documentApi, uploadToStorage } from "@/lib/api";
import { labelCode } from "@/lib/guardrails";
import type { ConfirmUploadResponse, DocumentInfo } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { CodeBadges } from "@/components/shared/code-badges";

const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.csv,.html,.htm,.eml,.txt";
// Startup workspaces (F04-NR-09, owner decision 2026-11-23); the server enforces the same rule.
const FOUNDER_ACCEPT = ".pdf,.pptx,.docx,.xlsx";
export const FOUNDER_MAX_BYTES = 25 * 1024 * 1024;
type Step = "idle" | "preparing" | "uploading" | "analysing" | "done" | "error";
const STEP_TEXT: Partial<Record<Step, string>> = {
  preparing: "Preparing a secure upload…",
  uploading: "Uploading to document storage…",
  analysing: "Checking the document (viruses, sensitive data, hidden text) and indexing it…",
};

/** Outcome panel for an ingestion result (F02-T05 quarantine, F02-T06 hidden text). */
export function UploadResult({ result }: { result: ConfirmUploadResponse }) {
  // owner decision 2026-11-23: every upload is virus-scanned before it is stored (fail closed)
  if (result.status === "rejected_malware")
    return (
      <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-4">
        <p className="font-medium text-red-900">Refused — malware found</p>
        <p className="mt-1 text-sm text-red-800">
          The virus scan found malware in this file. It was deleted; nothing was stored or analysed. If you
          expected a clean file, scan your copy and ask the sender for a new one.
        </p>
      </div>
    );
  if (result.status === "scan_unavailable")
    return (
      <div role="alert" className="rounded-md border border-amber-200 bg-amber-50 p-4">
        <p className="font-medium text-amber-900">Not accepted — virus scan unavailable</p>
        <p className="mt-1 text-sm text-amber-800">{result.message}</p>
      </div>
    );
  if (result.status === "quarantined")
    return (
      <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-4">
        <p className="font-medium text-red-900">Quarantined — sensitive data found</p>
        <p className="mt-1 text-sm text-red-800">{result.message}</p>
        <p className="mt-2 text-xs text-red-700">
          Administrators decide in the <Link href="/approvals" className="underline">approval queue</Link>.
        </p>
      </div>
    );
  if (result.status === "failed")
    return (
      <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-4">
        <p className="font-medium text-red-900">The document could not be processed</p>
        <p className="mt-1 text-sm text-red-800">Nothing was indexed. Check the file and try again.</p>
      </div>
    );
  if (result.content_flags.length > 0)
    return (
      <div role="status" className="rounded-md border border-amber-200 bg-amber-50 p-4">
        <p className="font-medium text-amber-900">Stored — hidden text found</p>
        <p className="mt-1 text-sm text-amber-800">{result.message}</p>
        <CodeBadges codes={result.content_flags.map((c) => labelCode(c))} className="mt-2" />
        <p className="mt-2 text-xs text-amber-700">
          A review item was created in the <Link href="/approvals" className="underline">approval queue</Link>.
        </p>
      </div>
    );
  return (
    <div role="status" className="rounded-md border border-green-200 bg-green-50 p-4">
      <p className="font-medium text-green-900">Stored and indexed</p>
      <p className="mt-1 text-sm text-green-800">{result.message}</p>
    </div>
  );
}

/** Upload a document, or (``replaces``) a new version of one — the earlier version is kept (F30-T14). */
export function UploadPanel({ replaces, onDone, founder }: { replaces?: DocumentInfo; onDone?: () => void; founder?: boolean } = {}) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [result, setResult] = useState<ConfirmUploadResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = step === "preparing" || step === "uploading" || step === "analysing";

  async function upload() {
    if (!file) return;
    setResult(null);
    setError(null);
    if (founder && !/\.(pdf|pptx|docx|xlsx)$/i.test(file.name)) {
      setError("Upload a PDF, PowerPoint (.pptx), Word (.docx) or Excel (.xlsx) file.");
      setStep("error");
      return;
    }
    if (founder && file.size > FOUNDER_MAX_BYTES) {
      setError("Files can be at most 25 MB.");
      setStep("error");
      return;
    }
    const contentType = file.type || "application/octet-stream";
    try {
      setStep("preparing");
      const { upload_url, s3_key } = await documentApi.presign(file.name, contentType);
      setStep("uploading");
      await uploadToStorage(upload_url, file, contentType);
      setStep("analysing");
      const confirmed = await documentApi.confirm(s3_key, file.name, replaces?.id);
      setResult(confirmed);
      setStep("done");
      qc.invalidateQueries({ queryKey: ["ingestion-jobs"] });
      qc.invalidateQueries({ queryKey: ["documents"] });
      onDone?.();
      if (input.current) input.current.value = "";
      setFile(null);
    } catch (err) {
      setError(describeError(err));
      setStep("error");
    }
  }

  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold text-gray-900">
          {replaces ? `Upload a new version of ${replaces.file_name}` : "Upload a document"}
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          {replaces
            ? `This becomes version ${replaces.version_number + 1}. Version ${replaces.version_number} and earlier are kept unchanged; search and AI analysis use the newest version.`
            : founder
              ? "Pitch deck, financial model or response documents: PDF, PowerPoint, Word or Excel, up to 25 MB. Every file is scanned for viruses; files with sensitive personal data are quarantined; hidden text is removed before AI analysis."
              : "Pitch decks, data-room files, emails and spreadsheets (up to 100 MB). Every file is scanned for viruses; documents with sensitive personal data are quarantined; hidden text is removed before search and AI analysis."}
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor={replaces ? `document-file-${replaces.id}` : "document-file"} className="sr-only">
            {replaces ? "New version file" : "Document file"}
          </label>
          <input
            id={replaces ? `document-file-${replaces.id}` : "document-file"}
            ref={input}
            type="file"
            accept={founder ? FOUNDER_ACCEPT : ACCEPT}
            disabled={busy}
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setResult(null);
              setError(null);
              setStep("idle");
            }}
            className="text-sm text-gray-700 file:mr-3 file:rounded-md file:border-0 file:bg-gray-100 file:px-3 file:py-1.5 file:text-sm"
          />
          <button
            onClick={upload}
            disabled={!file || busy}
            className="rounded-md bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50"
          >
            Upload
          </button>
        </div>
        {busy && <p role="status" aria-live="polite" className="text-sm text-gray-600">{STEP_TEXT[step]}</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        {result && <UploadResult result={result} />}
      </CardContent>
    </Card>
  );
}
