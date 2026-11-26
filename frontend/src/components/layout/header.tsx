"use client";

import { useAuth } from "@/lib/auth";
import { isFounderApp, isStartupWorkspace } from "@/lib/workspace";
import { NotificationBell } from "@/components/notifications/notification-bell";

// VC-OS roles in display order; Keycloak's technical roles (e.g. "default-roles-vc-os") are not shown.
const SHOWN_ROLES = ["platform_admin", "platform_viewer", "admin", "partner", "analyst", "viewer"];
export function displayRole(roles: string[]): string | undefined {
  return SHOWN_ROLES.find((r) => roles.includes(r))?.replace("_", " ");
}

export function Header() {
  const { user, logout } = useAuth();

  return (
    <header className="flex h-14 items-center justify-between border-b border-gray-200 bg-white px-6">
      <div />
      <div className="flex items-center gap-4">
        {user && (
          <>
            {/* notifications are a VC/platform feature; founders have none yet */}
            {!isFounderApp() && !isStartupWorkspace(user.tenant_id) && <NotificationBell />}
            <span className="text-sm text-gray-600">{user.name || user.email}</span>
            {displayRole(user.roles) && (
              <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
                {displayRole(user.roles)}
              </span>
            )}
            <button
              onClick={logout}
              className="text-sm text-gray-500 hover:text-gray-800 transition-colors"
            >
              Sign out
            </button>
          </>
        )}
      </div>
    </header>
  );
}
