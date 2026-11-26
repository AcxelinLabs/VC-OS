"use client";

import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { ErrorState, RequireRole } from "@/components/shared/states";
import { UserManagement } from "@/components/admin/user-management";

/** Startup workspace admin: team members (startup roles: admin, viewer — F29). */
export default function StartupTeamPage() {
  const { user } = useAuth();
  return (
    <RequireRole roles={["admin"]} need="workspace admin">
      {!isStartupWorkspace(user?.tenant_id) ? <ErrorState message="This page is for startup workspaces." /> : (
        <div className="mx-auto max-w-4xl space-y-6">
          <h1 className="text-2xl font-bold text-gray-900">Team</h1>
          <UserManagement selfId={user?.sub} />
        </div>
      )}
    </RequireRole>
  );
}
