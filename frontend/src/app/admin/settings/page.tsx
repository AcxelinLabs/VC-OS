"use client";

import { RequireRole } from "@/components/shared/states";
import { SettingsForm } from "@/components/admin/settings-form";

export default function AdminSettingsPage() {
  return (
    <RequireRole roles={["admin"]} need="admin">
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Workspace settings</h1>
        <SettingsForm />
      </div>
    </RequireRole>
  );
}
