"use client";

import { RequireRole, ErrorState } from "@/components/shared/states";
import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { FeedbackPanel } from "@/components/startup/feedback";

/** F05: improvement feedback on the founder's own documents. */
export default function StartupFeedbackPage() {
  const { user, hasRole } = useAuth();
  return (
    <RequireRole>
      {!isStartupWorkspace(user?.tenant_id) ? <ErrorState message="This page is for startup workspaces." /> : (
        <div className="mx-auto max-w-4xl space-y-6">
          <h1 className="text-2xl font-bold text-gray-900">Feedback</h1>
          <FeedbackPanel canGenerate={hasRole("admin")} />
        </div>
      )}
    </RequireRole>
  );
}
