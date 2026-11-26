"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { RequireRole, ErrorState } from "@/components/shared/states";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { PlanPanel } from "@/components/startup/plan";

function PlanContent() {
  const { user, hasRole } = useAuth();
  const returned = useSearchParams().get("checkout");
  return !isStartupWorkspace(user?.tenant_id) ? <ErrorState message="This page is for startup workspaces." /> : (
    <div className="mx-auto max-w-4xl space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Plan</h1>
      <PlanPanel canBuy={hasRole("admin")} returned={returned} />
    </div>
  );
}

/** F06: the founder's plan, review allowance and upgrades (Stripe-hosted checkout). */
export default function StartupPlanPage() {
  return (
    <RequireRole>
      <Suspense fallback={null}><PlanContent /></Suspense>
    </RequireRole>
  );
}
