"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { founderApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { ErrorState, LoadingState } from "@/components/shared/states";
import { ConsentRenewal, FounderLanding } from "@/components/startup/founder";
import { Card, CardContent } from "@/components/ui/card";

function Workspace() {
  const q = useQuery({ queryKey: ["startup-workspace"], queryFn: founderApi.workspace });
  if (q.isLoading) return <LoadingState label="Opening your workspace…" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const ws = q.data!;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">{ws.display_name}</h1>
        <p className="text-sm text-gray-500">Your private startup workspace · role: {ws.role}</p>
      </div>
      {!ws.consent_current && <ConsentRenewal />}
      <Card>
        <CardContent className="space-y-2 text-sm text-gray-700">
          <p><Link href="/startup/documents" className="font-medium text-brand-700 underline">Upload your pitch deck, financial model or response documents</Link> (PDF, PowerPoint, Word or Excel, up to 25 MB).</p>
          <p>Each change is a new version; earlier versions are kept.</p>
          <p><Link href="/startup/feedback" className="font-medium text-brand-700 underline">Get feedback on your pitch</Link>: strengths, weaknesses and slide-by-slide suggestions based only on your documents.</p>
          <p className="text-gray-500">Your workspace is never shared with VC firms. To show an investor something, send it yourself.</p>
        </CardContent>
      </Card>
    </div>
  );
}

/** Founder app entry (F04): landing → onboarding → workspace. */
export default function StartupHome() {
  const { status, user, error } = useAuth();
  const router = useRouter();
  const noWorkspace = status === "authenticated" && !!user && !user.tenant_id;
  useEffect(() => { if (noWorkspace) router.replace("/startup/onboarding"); }, [noWorkspace, router]);

  if (status === "loading") return <LoadingState label="Signing in…" />;
  if (status === "unavailable") return <ErrorState message={error || "Sign-in is unavailable."} />;
  if (status === "signed_out" || !user) return <FounderLanding />;
  if (noWorkspace) return <LoadingState label="Setting up your workspace…" />;
  if (!isStartupWorkspace(user.tenant_id))
    return <ErrorState message="This is the founder app. VC firm and platform accounts use the main VC-OS app." />;
  return <Workspace />;
}
