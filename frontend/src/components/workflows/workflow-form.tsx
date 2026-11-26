"use client";

import { useState } from "react";
import type { WorkflowType } from "@/types";

/**
 * Run form for the agent-runtime workflows (F02-T10). Fields mirror the typed configs in
 * services/agent-runtime/app/core/workflow_handlers.py (extra fields are rejected there).
 */
export const WORKFLOWS: Record<WorkflowType, { label: string; help: string; fields: ("startup_name" | "sector" | "stage" | "description" | "template_type")[] }> = {
  startup_intake: { label: "Startup intake", help: "Scores the startup and drafts an IC brief.", fields: ["startup_name", "template_type"] },
  full_diligence: {
    label: "Full diligence",
    help: "Market, financial and risk analysis, scorecard and a memo.",
    fields: ["startup_name", "sector", "stage", "description", "template_type"],
  },
  portfolio_health: { label: "Portfolio health", help: "Reads KPIs, runway and anomalies for a portfolio company.", fields: [] },
  market_scan: { label: "Market scan", help: "Market analysis, competitors, trends and peers.", fields: ["startup_name", "sector", "stage", "description"] },
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface WorkflowRequest {
  workflow_type: WorkflowType;
  startup_id: string;
  config: Record<string, string>;
}

/** Validates like the service does; returns field errors (empty = valid). */
export function validate(req: WorkflowRequest): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!UUID.test(req.startup_id.trim())) errors.startup_id = "Enter the startup's ID (a UUID).";
  for (const f of WORKFLOWS[req.workflow_type].fields) {
    if (["startup_name", "sector", "stage"].includes(f) && !(req.config[f] || "").trim()) errors[f] = "Required.";
  }
  return errors;
}

export function buildRequest(type: WorkflowType, startupId: string, values: Record<string, string>): WorkflowRequest {
  const config: Record<string, string> = {};
  for (const f of WORKFLOWS[type].fields) {
    const v = (values[f] || "").trim();
    if (v) config[f] = v;
  }
  return { workflow_type: type, startup_id: startupId.trim(), config };
}

const LABELS: Record<string, string> = {
  startup_name: "Startup name", sector: "Sector", stage: "Stage", description: "Description", template_type: "Memo template",
};

export function WorkflowForm({ busy, onSubmit }: { busy: boolean; onSubmit: (req: WorkflowRequest) => void }) {
  const [type, setType] = useState<WorkflowType>("portfolio_health");
  const [startupId, setStartupId] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const req = buildRequest(type, startupId, values);
    const found = validate(req);
    setErrors(found);
    if (Object.keys(found).length === 0) onSubmit(req);
  }

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <div>
        <label htmlFor="wf-type" className="block text-sm font-medium text-gray-700">Workflow</label>
        <select id="wf-type" value={type} disabled={busy} onChange={(e) => { setType(e.target.value as WorkflowType); setErrors({}); }}
          className="mt-1 w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm">
          {Object.entries(WORKFLOWS).map(([key, w]) => <option key={key} value={key}>{w.label}</option>)}
        </select>
        <p className="mt-1 text-xs text-gray-500">{WORKFLOWS[type].help}</p>
      </div>
      <div>
        <label htmlFor="wf-startup" className="block text-sm font-medium text-gray-700">Startup ID</label>
        <input id="wf-startup" value={startupId} disabled={busy} onChange={(e) => setStartupId(e.target.value)}
          aria-invalid={!!errors.startup_id} aria-describedby={errors.startup_id ? "wf-startup-error" : undefined}
          className="mt-1 w-full rounded-md border border-gray-300 px-3 py-1.5 font-mono text-sm" placeholder="00000000-0000-0000-0000-000000000000" />
        {errors.startup_id && <p id="wf-startup-error" className="mt-1 text-xs text-red-700">{errors.startup_id}</p>}
      </div>
      {WORKFLOWS[type].fields.map((f) => (
        <div key={f}>
          <label htmlFor={`wf-${f}`} className="block text-sm font-medium text-gray-700">{LABELS[f]}</label>
          {f === "template_type" ? (
            <select id={`wf-${f}`} value={values[f] || (type === "full_diligence" ? "full_memo" : "ic_brief")} disabled={busy}
              onChange={(e) => setValues((v) => ({ ...v, [f]: e.target.value }))}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm">
              <option value="ic_brief">IC brief</option>
              <option value="full_memo">Full memo</option>
            </select>
          ) : f === "description" ? (
            <textarea id={`wf-${f}`} value={values[f] || ""} disabled={busy} maxLength={4000}
              onChange={(e) => setValues((v) => ({ ...v, [f]: e.target.value }))}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" rows={3} />
          ) : (
            <input id={`wf-${f}`} value={values[f] || ""} disabled={busy}
              aria-invalid={!!errors[f]} onChange={(e) => setValues((v) => ({ ...v, [f]: e.target.value }))}
              className="mt-1 w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm" />
          )}
          {errors[f] && <p className="mt-1 text-xs text-red-700">{errors[f]}</p>}
        </div>
      ))}
      <button type="submit" disabled={busy}
        className="rounded-md bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-50">
        {busy ? "Running…" : "Run workflow"}
      </button>
    </form>
  );
}
