"use client";

import { useAuth } from "@/lib/auth";
import { isStartupWorkspace } from "@/lib/workspace";
import { ErrorState, RequireRole } from "@/components/shared/states";
import { SettingsForm } from "@/components/admin/settings-form";
import { DeleteWorkspace } from "@/components/startup/founder";

export default function StartupSettingsPage() {
  const { user } = useAuth();
  return (
    <RequireRole roles={["admin"]} need="workspace admin">
      {!isStartupWorkspace(user?.tenant_id) ? <ErrorState message="This page is for startup workspaces." /> : (
        <div className="mx-auto max-w-3xl space-y-6">
          <h1 className="text-2xl font-bold text-gray-900">Workspace settings</h1>
          <SettingsForm />
          <DeleteWorkspace />
        </div>
      )}
    </RequireRole>
  );
}
