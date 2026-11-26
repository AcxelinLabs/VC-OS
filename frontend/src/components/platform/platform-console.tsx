"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { consoleError, downloadPlatformUsageCsv, platformApi } from "@/lib/api";
import type { CreatedTenant, PlatformTenant, PlatformUsage, RegistrySync } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { formatUsd } from "@/components/usage/usage-format";

export const PLATFORM_TENANT = process.env.NEXT_PUBLIC_PLATFORM_TENANT_ID || "vcos-platform";
const TENANT_ID = /^[a-z0-9][a-z0-9:_-]{2,99}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

type NewTenant = { tenant_id: string; display_name: string; plan: string; admin_email: string; admin_first_name: string; admin_last_name: string };

export function validateTenant(v: NewTenant): Record<string, string> {
  const e: Record<string, string> = {};
  if (!TENANT_ID.test(v.tenant_id) || v.tenant_id === PLATFORM_TENANT)
    e.tenant_id = "3–100 lower-case letters, digits, '-', '_' (startup workspaces: startup-sandbox:<id>).";
  if (!v.display_name.trim()) e.display_name = "Enter the organisation's name.";
  if (!/^[a-z0-9_-]{1,32}$/.test(v.plan)) e.plan = "Lower-case plan label.";
  if (!EMAIL.test(v.admin_email.trim())) e.admin_email = "Enter the first admin's e-mail.";
  if (!v.admin_first_name.trim()) e.admin_first_name = "Required.";
  if (!v.admin_last_name.trim()) e.admin_last_name = "Required.";
  return e;
}

/** Cost per tenant for the latest weeks (no tenant content — totals only). */
export function costByTenant(usage: PlatformUsage) {
  const last = usage.weeks.length - 1;
  return usage.tenants.map((t) => ({ tenant_id: t.tenant_id, thisWeek: t.weeks[last]?.total_cost_usd ?? 0,
                                     lastWeek: t.weeks[last - 1]?.total_cost_usd ?? 0, total: t.total_cost_usd }));
}

function CreateTenant({ onCreated }: { onCreated: (c: CreatedTenant) => void }) {
  const [v, setV] = useState<NewTenant>({ tenant_id: "", display_name: "", plan: "standard", admin_email: "", admin_first_name: "", admin_last_name: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const create = useMutation({ mutationFn: platformApi.createTenant, onSuccess: onCreated });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const found = validateTenant(v);
    setErrors(found);
    if (!Object.keys(found).length) create.mutate({ ...v, admin_email: v.admin_email.trim() });
  };
  const field = (k: keyof NewTenant, label: string) => (
    <label className="block text-sm">
      <span className="text-gray-700">{label}</span>
      <input value={v[k]} aria-invalid={!!errors[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })}
             className="mt-1 w-full rounded-md border border-gray-300 px-2 py-1.5 text-sm" />
      {errors[k] && <span className="text-xs text-red-700">{errors[k]}</span>}
    </label>
  );
  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      {field("tenant_id", "Tenant id")}
      {field("display_name", "Organisation name")}
      {field("plan", "Plan")}
      {field("admin_email", "First admin e-mail")}
      {field("admin_first_name", "First name")}
      {field("admin_last_name", "Last name")}
      <div className="sm:col-span-3 flex items-center gap-3">
        <button type="submit" disabled={create.isPending}
                className="rounded-md bg-brand-600 px-3 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
          {create.isPending ? "Creating…" : "Create tenant"}
        </button>
        {create.isError && <span role="alert" className="text-sm text-red-700">{consoleError(create.error)}</span>}
      </div>
    </form>
  );
}

function TenantRow({ t, canEdit }: { t: PlatformTenant; canEdit: boolean }) {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const change = useMutation({
    mutationFn: (status: "active" | "suspended") => platformApi.updateTenant(t.tenant_id, { status }),
    onSuccess: () => { setConfirm(false); qc.invalidateQueries({ queryKey: ["platform-tenants"] }); },
  });
  const suspended = t.status === "suspended";
  return (
    <tr className="border-b border-gray-50">
      <td className="px-6 py-3"><span className="block font-medium text-gray-900">{t.display_name}</span>
        <span className="block font-mono text-xs text-gray-500">{t.tenant_id}</span>
        {change.isError && <span role="alert" className="block text-xs text-red-700">{consoleError(change.error)}</span>}
      </td>
      <td className="px-3 py-3 text-sm">{t.tenant_class === "startup" ? "Startup" : "VC firm"}</td>
      <td className="px-3 py-3 text-sm">{t.plan}</td>
      <td className="px-3 py-3">
        <span className={`rounded-full px-2 py-0.5 text-xs ${suspended ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>{t.status}</span>
      </td>
      <td className="px-6 py-3 text-right">
        {canEdit && (suspended ? (
          <button type="button" onClick={() => change.mutate("active")} disabled={change.isPending}
                  className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50">Reactivate</button>
        ) : confirm ? (
          <span className="inline-flex gap-2">
            <button type="button" onClick={() => change.mutate("suspended")} disabled={change.isPending}
                    className="rounded bg-red-600 px-2 py-1 text-xs text-white">Confirm suspend</button>
            <button type="button" onClick={() => setConfirm(false)} className="text-xs text-gray-600">Cancel</button>
          </span>
        ) : (
          <button type="button" onClick={() => setConfirm(true)}
                  className="rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50">Suspend</button>
        ))}
      </td>
    </tr>
  );
}

function CostTable() {
  const q = useQuery({ queryKey: ["platform-usage"], queryFn: () => platformApi.usage(8) });
  const [err, setErr] = useState<string | null>(null);
  const download = async () => {
    setErr(null);
    try {
      const blob = await downloadPlatformUsageCsv(12);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = "vcos-ai-cost.csv"; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { setErr(consoleError(e)); }
  };
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-gray-900">AI cost by tenant</h2>
          <button type="button" onClick={download} className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50">Export CSV (12 weeks)</button>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {err && <p role="alert" className="px-6 py-2 text-sm text-red-700">{err}</p>}
        {q.isLoading && <LoadingState label="Loading cost…" />}
        {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
        {q.data && (q.data.tenants.length === 0 ? <p className="px-6 py-6 text-center text-sm text-gray-500">No AI usage in the last 8 weeks.</p> : (
          <table className="w-full text-sm" aria-label="AI cost by tenant">
            <thead><tr className="border-b border-gray-100 text-left text-xs text-gray-500">
              <th className="px-6 py-2 font-medium">Tenant</th>
              <th className="px-3 py-2 text-right font-medium">This week (in progress)</th>
              <th className="px-3 py-2 text-right font-medium">Last week</th>
              <th className="px-6 py-2 text-right font-medium">8 weeks</th>
            </tr></thead>
            <tbody>
              {costByTenant(q.data).map((r) => (
                <tr key={r.tenant_id} className="border-b border-gray-50">
                  <td className="px-6 py-2 font-mono text-xs">{r.tenant_id}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatUsd(r.thisWeek)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatUsd(r.lastWeek)}</td>
                  <td className="px-6 py-2 text-right font-medium tabular-nums">{formatUsd(r.total)}</td>
                </tr>
              ))}
              <tr><td className="px-6 py-2 font-medium">All tenants</td><td /><td />
                <td className="px-6 py-2 text-right font-semibold tabular-nums">{formatUsd(q.data.total_cost_usd)}</td></tr>
            </tbody>
          </table>
        ))}
      </CardContent>
    </Card>
  );
}

/** Registers workspaces that have accounts but are not in the registry (e.g. seeded by the realm file). */
export function syncSummary(r: RegistrySync): string {
  if (!r.added.length) return "No missing tenants: every workspace with accounts is registered.";
  const n = r.added.length;
  return `Added ${n} existing tenant${n === 1 ? "" : "s"}: ${r.added.map((t) => t.tenant_id).join(", ")}. `
    + "Their name is the tenant id until you change it.";
}

function SyncTenants() {
  const qc = useQueryClient();
  const sync = useMutation({ mutationFn: platformApi.syncTenants,
                             onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-tenants"] }) });
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <button type="button" onClick={() => sync.mutate()} disabled={sync.isPending}
              className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50 disabled:opacity-50">
        {sync.isPending ? "Looking for tenants…" : "Find existing tenants"}
      </button>
      <span className="text-xs text-gray-500">Adds workspaces that have user accounts but were not created here.</span>
      {sync.isSuccess && <span role="status" className="text-xs text-green-700">{syncSummary(sync.data)}</span>}
      {sync.isError && <span role="alert" className="text-xs text-red-700">{consoleError(sync.error)}</span>}
    </div>
  );
}

/** SaaS platform console (F29-NR-01/02/03/12): tenant registry and cost — never tenant content. */
export function PlatformConsole({ canEdit }: { canEdit: boolean }) {
  const qc = useQueryClient();
  const [created, setCreated] = useState<CreatedTenant | null>(null);
  const q = useQuery({ queryKey: ["platform-tenants"], queryFn: platformApi.tenants });
  return (
    <div className="space-y-6">
      {canEdit && (
        <Card>
          <CardHeader><h2 className="text-base font-semibold text-gray-900">New tenant</h2></CardHeader>
          <CardContent className="space-y-4">
            {created && (
              <div role="status" className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm">
                <p className="font-medium">{created.tenant.display_name} ({created.tenant.tenant_id}) was created.</p>
                <p className="mt-1">First admin {created.admin.email} — temporary password (shown only now):{" "}
                  <code data-testid="tenant-admin-password" className="rounded bg-white px-2 py-0.5 font-mono">{created.temporary_password}</code></p>
                <button type="button" onClick={() => setCreated(null)} className="mt-2 text-xs underline">Done</button>
              </div>
            )}
            <CreateTenant onCreated={(c) => { setCreated(c); qc.invalidateQueries({ queryKey: ["platform-tenants"] }); }} />
          </CardContent>
        </Card>
      )}
      {canEdit && <SyncTenants />}
      {q.isLoading && <LoadingState label="Loading tenants…" />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (q.data.length === 0 ? <EmptyState>No tenants registered yet.</EmptyState> : (
        <Card>
          <CardContent className="p-0">
            <table className="w-full text-sm" aria-label="Tenants">
              <thead><tr className="border-b border-gray-100 text-left text-xs text-gray-500">
                <th className="px-6 py-2 font-medium">Tenant</th><th className="px-3 py-2 font-medium">Type</th>
                <th className="px-3 py-2 font-medium">Plan</th><th className="px-3 py-2 font-medium">Status</th>
                <th className="px-6 py-2 text-right font-medium">{canEdit ? "Actions" : ""}</th>
              </tr></thead>
              <tbody>{q.data.map((t) => <TenantRow key={t.tenant_id} t={t} canEdit={canEdit} />)}</tbody>
            </table>
          </CardContent>
        </Card>
      ))}
      <CostTable />
    </div>
  );
}
