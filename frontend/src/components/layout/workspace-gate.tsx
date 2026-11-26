"use client";

/**
 * F04 (gap found 2026-11-23): an account without a workspace (self-registered, never onboarded) that
 * opens the VC app gets an explanation instead of pages whose every request the services refuse.
 * The founder app (/startup) handles such accounts itself (onboarding).
 */
import type { ReactNode } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { isFounderApp } from "@/lib/workspace";

export function NoWorkspace({ onSignOut }: { onSignOut: () => void }) {
  return (
    <div role="alert" className="mx-auto mt-16 max-w-lg rounded-lg border border-amber-300 bg-amber-50 p-6 text-sm">
      <h1 className="text-lg font-semibold text-gray-900">This account has no VC-OS workspace</h1>
      <p className="mt-3 text-gray-700">
        <span className="font-medium">Founders:</span> continue in the founder app to create your startup workspace.
      </p>
      {/* a full page load: the founder app signs in with its own client (lib/auth.tsx picks it by path) */}
      <a href="/startup" className="mt-2 inline-block rounded-md bg-brand-600 px-3 py-2 font-medium text-white hover:bg-brand-700">
        Open the founder app
      </a>
      <p className="mt-4 text-gray-700">
        <span className="font-medium">VC firm staff:</span> ask your firm&apos;s administrator to add you. An account
        created by signing up cannot be moved into a firm&apos;s workspace.
      </p>
      <button type="button" onClick={onSignOut} className="mt-4 text-sm text-gray-600 underline">Sign out</button>
    </div>
  );
}

export function WorkspaceGate({ children }: { children: ReactNode }) {
  const { status, user, logout } = useAuth();
  const pathname = usePathname();
  if (status === "authenticated" && user && !user.tenant_id && !isFounderApp(pathname ?? undefined))
    return <NoWorkspace onSignOut={logout} />;
  return <>{children}</>;
}
