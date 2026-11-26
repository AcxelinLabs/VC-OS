"use client";

import { useAuth } from "@/lib/auth";
import { Card, CardHeader, CardContent } from "@/components/ui/card";

export default function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Settings</h1>

      <Card>
        <CardHeader>
          <h2 className="text-base font-semibold text-gray-900">Profile</h2>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-500">Name</label>
            <p className="mt-1 text-sm text-gray-900">{user?.name || "—"}</p>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-500">Email</label>
            <p className="mt-1 text-sm text-gray-900">{user?.email || "—"}</p>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-500">Roles</label>
            <div className="mt-1 flex gap-2">
              {user?.roles.map((role) => (
                <span key={role} className="rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700">
                  {role}
                </span>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-500">Tenant</label>
            <p className="mt-1 text-sm text-gray-900">{user?.tenant_id || "—"}</p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="text-base font-semibold text-gray-900">System</h2>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex justify-between">
            <span className="text-gray-500">Keycloak</span>
            <span className="text-gray-900">{process.env.NEXT_PUBLIC_KEYCLOAK_URL || "http://localhost:8180"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-500">API Gateway</span>
            <span className="text-gray-900">{process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080"}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-500">LLM Provider</span>
            <span className="text-gray-900">Claude + Ollama (hybrid)</span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
