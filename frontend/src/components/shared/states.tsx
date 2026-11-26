"use client";

import type { ReactNode } from "react";
import { describeError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Card, CardContent } from "@/components/ui/card";

/** Loading placeholder with an accessible status role. */
export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="flex h-40 items-center justify-center text-sm text-gray-500">
      {label}
    </div>
  );
}

/** Error panel with the user-facing reason and an optional retry. */
export function ErrorState({ error, message, onRetry }: { error?: unknown; message?: string; onRetry?: () => void }) {
  return (
    <Card>
      <CardContent>
        <div role="alert" className="flex items-start justify-between gap-4 py-2">
          <p className="text-sm text-red-700">{message || describeError(error)}</p>
          {onRetry && (
            <button onClick={onRetry} className="rounded-md border border-gray-300 px-3 py-1 text-sm text-gray-700 hover:bg-gray-50">
              Retry
            </button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <Card>
      <CardContent>
        <p className="py-8 text-center text-sm text-gray-500">{children}</p>
      </CardContent>
    </Card>
  );
}

export function PermissionDenied({ need }: { need: string }) {
  return (
    <Card>
      <CardContent>
        <div role="alert" className="py-6 text-center">
          <p className="font-medium text-gray-900">You do not have access to this page.</p>
          <p className="mt-1 text-sm text-gray-500">It requires the {need} role. Ask an administrator if you need it.</p>
        </div>
      </CardContent>
    </Card>
  );
}

/**
 * Renders children only for a signed-in user with one of ``roles`` (when given). The services
 * enforce roles independently; this only avoids showing actions the user cannot take.
 */
export function RequireRole({ roles, need, children }: { roles?: string[]; need?: string; children: ReactNode }) {
  const { status, error, hasRole } = useAuth();
  if (status === "loading") return <LoadingState label="Signing in…" />;
  if (status === "unavailable") return <ErrorState message={error || "Sign-in is unavailable."} />;
  if (status === "signed_out") return <ErrorState message="You are signed out." />;
  if (roles && !hasRole(...roles)) return <PermissionDenied need={need || roles.join(" or ")} />;
  return <>{children}</>;
}
