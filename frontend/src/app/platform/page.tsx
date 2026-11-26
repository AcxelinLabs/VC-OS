"use client";

import { useAuth } from "@/lib/auth";
import { ErrorState, LoadingState, PermissionDenied } from "@/components/shared/states";
import { PLATFORM_TENANT, PlatformConsole } from "@/components/platform/platform-console";

/** Platform roles count only for users of the platform tenant (the services enforce the same rule). */
export default function PlatformPage() {
  const { status, error, user, hasRole } = useAuth();
  if (status === "loading") return <LoadingState label="Signing in…" />;
  if (status === "unavailable") return <ErrorState message={error || "Sign-in is unavailable."} />;
  const platformUser = user?.tenant_id === PLATFORM_TENANT && hasRole("platform_admin", "platform_viewer");
  if (!platformUser) return <PermissionDenied need="platform admin or platform viewer" />;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Platform</h1>
      <PlatformConsole canEdit={hasRole("platform_admin")} />
    </div>
  );
}
