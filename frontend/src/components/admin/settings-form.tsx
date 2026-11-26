"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, consoleError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { TenantSettings } from "@/types";
import { Card, CardContent } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/shared/states";

type Draft = { ai_policy: TenantSettings["ai_policy"]; retention_days: string; web_research_enabled: boolean; monthly_budget_usd: string };

export function toDraft(s: TenantSettings): Draft {
  return { ai_policy: s.ai_policy, retention_days: s.retention_days?.toString() ?? "", web_research_enabled: s.web_research_enabled,
           monthly_budget_usd: s.monthly_budget_usd?.toString() ?? "" };
}

export function validateSettings(d: Draft): { errors: Record<string, string>; body?: Omit<TenantSettings, "version" | "updated_by" | "updated_at"> } {
  const errors: Record<string, string> = {};
  const retention = d.retention_days.trim() === "" ? null : Number(d.retention_days);
  if (retention !== null && (!Number.isInteger(retention) || retention < 30 || retention > 3650))
    errors.retention_days = "Between 30 and 3650 days, or empty to keep data until deleted.";
  const budget = d.monthly_budget_usd.trim() === "" ? null : Number(d.monthly_budget_usd);
  if (budget !== null && (!Number.isFinite(budget) || budget < 0 || budget > 1_000_000))
    errors.monthly_budget_usd = "A dollar amount from 0 to 1,000,000, or empty for no budget.";
  if (Object.keys(errors).length) return { errors };
  return { errors, body: { ai_policy: d.ai_policy, retention_days: retention, web_research_enabled: d.web_research_enabled,
                           monthly_budget_usd: budget } };
}

export { isStartupWorkspace } from "@/lib/workspace";
import { isStartupWorkspace } from "@/lib/workspace";

/** Tenant settings (F29-NR-07): AI policy, retention, web research, monthly AI budget.
 * Startup workspaces cannot set a retention period (F30-NR-22, owner decision 2026-11-22). */
export function SettingsForm() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const startup = isStartupWorkspace(user?.tenant_id);
  const q = useQuery({ queryKey: ["tenant-settings"], queryFn: adminApi.settings });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  useEffect(() => { if (q.data) setDraft(toDraft(q.data)); }, [q.data]);
  const save = useMutation({
    mutationFn: adminApi.saveSettings,
    onSuccess: (s) => { qc.setQueryData(["tenant-settings"], s); setSaved(true); },
  });
  if (q.isLoading || (q.data && !draft)) return <LoadingState label="Loading settings…" />;
  if (q.isError) return <ErrorState error={q.error} message={consoleError(q.error)} onRetry={() => q.refetch()} />;
  const d = draft!;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSaved(false);
    const { errors: found, body } = validateSettings(d);
    setErrors(found);
    if (body) save.mutate({ ...body, retention_days: startup ? null : body.retention_days, version: q.data!.version });
  };
  return (
    <Card>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-6">
          <fieldset className="space-y-2">
            <legend className="text-sm font-semibold text-gray-900">AI models for this workspace</legend>
            <label className="flex items-start gap-2 text-sm">
              <input type="radio" name="ai_policy" checked={d.ai_policy === "default"} onChange={() => setDraft({ ...d, ai_policy: "default" })} />
              <span><span className="font-medium">Standard</span> — the cheapest model that meets each task's measured quality bar;
                content with personal data always stays on self-hosted models.</span>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <input type="radio" name="ai_policy" checked={d.ai_policy === "self_hosted_only"} onChange={() => setDraft({ ...d, ai_policy: "self_hosted_only" })} />
              <span><span className="font-medium">Self-hosted only</span> — nothing is sent to external AI providers. Tasks that no
                self-hosted model can do at the required quality are refused.</span>
            </label>
          </fieldset>
          <label className="block text-sm">
            <span className="font-semibold text-gray-900">Monthly AI budget (USD)</span>
            <span className="block text-gray-600">Admins are notified at 80% and 100%. AI keeps working when the budget is reached.</span>
            <input inputMode="decimal" value={d.monthly_budget_usd} aria-invalid={!!errors.monthly_budget_usd}
                   onChange={(e) => setDraft({ ...d, monthly_budget_usd: e.target.value })} placeholder="No budget"
                   className="mt-1 w-48 rounded-md border border-gray-300 px-2 py-1.5" />
            {errors.monthly_budget_usd && <span className="block text-xs text-red-700">{errors.monthly_budget_usd}</span>}
          </label>
          {startup ? (
            <div className="text-sm" role="note">
              <span className="font-semibold text-gray-900">Data retention</span>
              <span className="block text-gray-600">
                Documents in a startup workspace are kept: materials used in an evaluation cannot be deleted or replaced.
                Upload a new version instead.
              </span>
            </div>
          ) : (
          <label className="block text-sm">
            <span className="font-semibold text-gray-900">Data retention (days)</span>
            <span className="block text-gray-600">
              Documents older than this are deleted every hour, with their stored file, extracted text, search index
              entries and entity mentions. Memos, scores and other analyses are kept, and fund policy documents are never
              deleted. Leave empty to keep documents until deleted.
            </span>
            <input inputMode="numeric" value={d.retention_days} aria-invalid={!!errors.retention_days}
                   onChange={(e) => setDraft({ ...d, retention_days: e.target.value })} placeholder="Until deleted"
                   className="mt-1 block w-48 rounded-md border border-gray-300 px-2 py-1.5" />
            {errors.retention_days && <span className="block text-xs text-red-700">{errors.retention_days}</span>}
          </label>
          )}
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={d.web_research_enabled} onChange={(e) => setDraft({ ...d, web_research_enabled: e.target.checked })} />
            <span>
              <span className="font-semibold text-gray-900">Allow web research</span>
              <span className="block text-gray-600">
                When off, no web searches are made for this workspace: market analysis runs without web results, and
                adverse-event screening of founders is refused (it cannot run without the web).
              </span>
            </span>
          </label>
          <div className="flex items-center gap-3">
            <button type="submit" disabled={save.isPending}
                    className="rounded-md bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
              {save.isPending ? "Saving…" : "Save settings"}
            </button>
            {saved && <span role="status" className="text-sm text-green-700">Saved (version {q.data!.version}).</span>}
            {save.isError && <span role="alert" className="text-sm text-red-700">{consoleError(save.error)}</span>}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
