"use client";

/**
 * Founder app building blocks (F04): landing (sign up / sign in), onboarding with consent, consent
 * renewal, legal documents, and workspace deletion. Authorization is enforced by the services; these
 * components only show what the signed-in founder may do.
 */
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { describeError, founderApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DATA_NOTICE, LEGAL_NOTICE, TERMS } from "@/content/legal";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/shared/states";

export function FounderLanding() {
  const { login, register } = useAuth();
  return (
    <div className="mx-auto max-w-xl space-y-6 py-10 text-center">
      <h1 className="text-3xl font-bold text-gray-900">VC-OS for founders</h1>
      <p className="text-gray-600">
        Upload your pitch materials to a private workspace and get AI feedback before you talk to investors.
        Nothing in your workspace is shared with any VC firm — you decide what to send, and you send it yourself.
      </p>
      <div className="flex justify-center gap-3">
        <button onClick={register} className="rounded-md bg-brand-600 px-5 py-2 text-sm font-medium text-white hover:bg-brand-700">
          Create an account
        </button>
        <button onClick={login} className="rounded-md border border-gray-300 px-5 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">
          Sign in
        </button>
      </div>
      <p className="text-xs text-gray-500">
        We send a link to verify your e-mail address. Read the <Link href="/startup/legal/data-notice" className="underline">data notice</Link>.
      </p>
    </div>
  );
}

function ConsentBoxes({ terms, notice, setTerms, setNotice }: {
  terms: boolean; notice: boolean; setTerms: (v: boolean) => void; setNotice: (v: boolean) => void;
}) {
  return (
    <fieldset className="space-y-2 text-sm">
      <legend className="sr-only">Agreements</legend>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
        <span>I accept the <Link href="/startup/legal/terms" target="_blank" className="underline">terms of use</Link> (version {TERMS.version}).</span>
      </label>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={notice} onChange={(e) => setNotice(e.target.checked)} />
        <span>I have read <Link href="/startup/legal/data-notice" target="_blank" className="underline">how VC-OS handles my startup&apos;s data</Link> (version {DATA_NOTICE.version}).</span>
      </label>
    </fieldset>
  );
}

/** First sign-in of a founder without a workspace: create the startup workspace (F04-NR-02/07/11). */
export function OnboardingForm({ onDone }: { onDone: () => void }) {
  const { refresh } = useAuth();
  const versions = useQuery({ queryKey: ["consent-documents"], queryFn: founderApi.consentDocuments });
  const [company, setCompany] = useState("");
  const [terms, setTerms] = useState(false);
  const [notice, setNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const onboard = useMutation({
    mutationFn: () => founderApi.onboard({
      company_name: company.trim() || undefined,
      accept_terms_version: versions.data!.terms_version,
      accept_data_notice_version: versions.data!.data_notice_version,
    }),
    onSuccess: async () => { await refresh(); onDone(); },
  });
  if (versions.isLoading) return <LoadingState label="Preparing your workspace…" />;
  if (versions.isError) return <ErrorState error={versions.error} onRetry={() => versions.refetch()} />;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!terms || !notice) { setError("Accept both documents to continue."); return; }
    if (company.length > 120) { setError("Use at most 120 characters for the company name."); return; }
    setError(null);
    onboard.mutate();
  };
  return (
    <Card className="mx-auto max-w-xl">
      <CardHeader>
        <h1 className="text-xl font-semibold text-gray-900">Create your startup workspace</h1>
        <p className="mt-1 text-sm text-gray-500">Only you and the people you invite can see it.</p>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          <label className="block text-sm">
            <span className="font-medium text-gray-900">Company name (optional)</span>
            <input value={company} onChange={(e) => setCompany(e.target.value)} maxLength={120}
                   className="mt-1 block w-full rounded-md border border-gray-300 px-3 py-1.5" placeholder="e.g. Helios Grid" />
          </label>
          <ConsentBoxes terms={terms} notice={notice} setTerms={setTerms} setNotice={setNotice} />
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          {onboard.isError && <p role="alert" className="text-sm text-red-700">{describeError(onboard.error)}</p>}
          <button type="submit" disabled={onboard.isPending}
                  className="rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
            {onboard.isPending ? "Creating…" : "Create workspace"}
          </button>
        </form>
      </CardContent>
    </Card>
  );
}

/** A member who has not accepted the current document versions (uploads are refused until then). */
export function ConsentRenewal() {
  const qc = useQueryClient();
  const [terms, setTerms] = useState(false);
  const [notice, setNotice] = useState(false);
  const accept = useMutation({
    mutationFn: () => founderApi.consent({ accept_terms_version: TERMS.version, accept_data_notice_version: DATA_NOTICE.version }),
    onSuccess: (ws) => qc.setQueryData(["startup-workspace"], ws),
  });
  return (
    <div role="region" aria-label="Accept the current terms" className="rounded-md border border-amber-300 bg-amber-50 p-4 space-y-3">
      <p className="font-medium text-amber-900">Accept the current terms to upload documents</p>
      <ConsentBoxes terms={terms} notice={notice} setTerms={setTerms} setNotice={setNotice} />
      <button onClick={() => accept.mutate()} disabled={!terms || !notice || accept.isPending}
              className="rounded-md bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
        Accept
      </button>
      {accept.isError && <p role="alert" className="text-sm text-red-700">{describeError(accept.error)}</p>}
    </div>
  );
}

export function LegalDocument({ doc }: { doc: { title: string; version: string; sections: { heading: string; body: string }[] } }) {
  return (
    <article className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold text-gray-900">{doc.title}</h1>
      <p className="text-sm text-gray-500">Version {doc.version}</p>
      <p role="note" className="text-sm text-gray-500">{LEGAL_NOTICE}</p>
      {doc.sections.map((s) => (
        <section key={s.heading}>
          <h2 className="font-semibold text-gray-900">{s.heading}</h2>
          <p className="mt-1 text-sm text-gray-700">{s.body}</p>
        </section>
      ))}
    </article>
  );
}

/** Workspace admin: erase the whole workspace (F04-NR-08). Typed confirmation. */
export function DeleteWorkspace() {
  const { logout } = useAuth();
  const [typed, setTyped] = useState("");
  const remove = useMutation({ mutationFn: founderApi.deleteWorkspace, onSuccess: () => setTimeout(logout, 2500) });
  return (
    <section aria-label="Delete workspace" className="rounded-md border border-red-200 bg-white p-4 space-y-3">
      <h2 className="font-semibold text-red-800">Delete this workspace</h2>
      <p className="text-sm text-gray-700">
        This erases every document, version, analysis and user account of the workspace. It cannot be undone.
        You will receive a confirmation e-mail.
      </p>
      <label className="block text-sm">
        <span>Type <strong>DELETE</strong> to confirm</span>
        <input value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type DELETE to confirm"
               className="mt-1 block w-48 rounded-md border border-gray-300 px-2 py-1.5" />
      </label>
      <button onClick={() => remove.mutate()} disabled={typed !== "DELETE" || remove.isPending || remove.isSuccess}
              className="rounded-md bg-red-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50">
        {remove.isPending ? "Deleting…" : "Delete workspace"}
      </button>
      {remove.isSuccess && <p role="status" className="text-sm text-green-700">The workspace was deleted. Signing you out…</p>}
      {remove.isError && <p role="alert" className="text-sm text-red-700">{describeError(remove.error)}</p>}
    </section>
  );
}
