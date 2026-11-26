"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { ErrorState, LoadingState } from "@/components/shared/states";
import { FounderLanding, OnboardingForm } from "@/components/startup/founder";

/** Founder without a workspace (F04-NR-11): create one. */
export default function OnboardingPage() {
  const { status, user, error } = useAuth();
  const router = useRouter();
  const hasStartup = status === "authenticated" && isStartupWorkspace(user?.tenant_id);
  useEffect(() => { if (hasStartup) router.replace("/startup"); }, [hasStartup, router]);

  if (status === "loading") return <LoadingState label="Signing in…" />;
  if (status === "unavailable") return <ErrorState message={error || "Sign-in is unavailable."} />;
  if (status === "signed_out" || !user) return <FounderLanding />;
  if (hasStartup) return <LoadingState label="Opening your workspace…" />;
  if (user.tenant_id) return <ErrorState message="This account already belongs to a VC-OS workspace." />;
  return <OnboardingForm onDone={() => router.replace("/startup")} />;
}
