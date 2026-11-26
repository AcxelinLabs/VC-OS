"use client";

import { useAuth } from "@/lib/auth";
import { RequireRole } from "@/components/shared/states";
import { UserManagement } from "@/components/admin/user-management";

export default function AdminUsersPage() {
  const { user } = useAuth();
  return (
    <RequireRole roles={["admin"]} need="admin">
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">Users</h1>
        <UserManagement selfId={user?.sub} />
      </div>
    </RequireRole>
  );
}
