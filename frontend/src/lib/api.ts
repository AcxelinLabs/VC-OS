/**
 * API client. Every call carries the signed-in user's bearer token (auth.tsx) and goes through
 * the Next.js proxy prefix of the service that owns the route: /svc/<service>/v1/... (rewrites in
 * next.config.mjs). The services enforce tenant, roles and guardrails themselves; the UI never
 * sends a tenant id.
 *
 * Fixed 2026-11-19: calls used to go to /api/v1/... (no service serves that path) without a token.
 */
import { getAccessToken } from "@/lib/auth";
import type {
  ConfirmUploadResponse,
  ConsentDocuments,
  StartupWorkspace,
  DocumentInfo,
  DocumentList,
  IngestionJob,
  Memo,
  PresignResponse,
  ReviewItem,
  TraceStep,
  WorkflowRun,
  WorkflowStatus,
  WorkflowType,
  WeeklyUsageReport,
  CreatedTenant,
  CreatedUser,
  NotificationList,
  PlatformTenant,
  RegistrySync,
  ImprovementMemo,
  FounderPlans,
  PlatformUsage,
  TenantSettings,
  TenantUser,
  TenantUsers,
} from "@/types";

export class ApiError extends Error {
  constructor(public status: number, public detail: string) {
    super(detail);
    this.name = "ApiError";
  }
}

export type Service =
  | "screening" | "memo" | "financial" | "risk" | "portfolio" | "approval" | "agent-runtime" | "ingestion" | "eval"
  | "iam";

function detailOf(body: string, fallback: string): string {
  try {
    const parsed = JSON.parse(body);
    if (typeof parsed?.detail === "string") return parsed.detail;
    if (Array.isArray(parsed?.detail)) return parsed.detail.map((d: any) => d?.msg).filter(Boolean).join("; ");
  } catch {
    /* not JSON */
  }
  return body || fallback;
}

export async function request<T>(service: Service, path: string, opts: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const res = await fetch(`/svc/${service}${path}`, {
    ...opts,
    headers: {
      ...(opts.body ? { "Content-Type": "application/json" } : {}),
      ...opts.headers,
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, detailOf(text, res.statusText));
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** A user-facing sentence for an API failure (never shows raw server text for 5xx). */
export function describeError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) return "Your session has expired. Sign in again.";
    if (err.status === 403) return "You do not have permission for this action.";
    if (err.status === 404) return "Not found — it may have been removed or belong to another workspace.";
    if (err.status === 409) return "Someone has already decided this item. Refresh to see the current state.";
    if (err.status === 422) return err.detail || "The request was not accepted.";
    if (err.status === 502) return "The AI model returned an invalid result; nothing was saved. Please retry.";
    if (err.status === 503) return err.detail || "A required service is unavailable; nothing was saved. Please retry.";
    return `The request failed (HTTP ${err.status}). Please retry.`;
  }
  if (err instanceof Error && err.message === "not signed in") return "You are not signed in.";
  return "The service could not be reached. Check your connection and retry.";
}

// ─── Screening / Startups ──────────────────────────────────────────────────
export const startupApi = {
  list: (page = 1) => request<{ items: any[]; total: number }>("screening", `/v1/pipeline/ranked?page=${page}`),
  get: (id: string) => request<any>("screening", `/v1/startups/${id}`),
  score: (id: string) => request<any>("screening", `/v1/startups/${id}/score`, { method: "POST" }),
};

// ─── Memos ─────────────────────────────────────────────────────────────────
export const memoApi = {
  list: (startupId?: string) =>
    request<Memo[]>("memo", `/v1/memos${startupId ? `?startup_id=${encodeURIComponent(startupId)}` : ""}`),
  get: (id: string) => request<Memo>("memo", `/v1/memos/${id}`),
  create: (body: { startup_id: string; startup_name: string; template_type: string }) =>
    request<Memo>("memo", "/v1/memos", { method: "POST", body: JSON.stringify(body) }),
  updateSection: (id: string, sectionName: string, content: string) =>
    request<Memo>("memo", `/v1/memos/${id}`, {
      method: "PUT", body: JSON.stringify({ section_name: sectionName, content }),
    }),
  /** F07: submit the current draft for partner approval (decided in the approval queue). */
  submit: (id: string) => request<Memo>("memo", `/v1/memos/${id}/submit`, { method: "POST" }),
  /** F07: an approved memo becomes a new draft version; the approved version stays exportable. */
  newDraft: (id: string) => request<Memo>("memo", `/v1/memos/${id}/new-draft`, { method: "POST" }),
  /** F07: Markdown or PDF file of the memo (or of a saved version). */
  exportFile: (id: string, format: "md" | "pdf", version?: number) =>
    downloadFile("memo", `/v1/memos/${id}/export?format=${format}${version ? `&version=${version}` : ""}`),
};

/** Fetch a file with the user's token; the file name comes from Content-Disposition. */
export async function downloadFile(service: Service, path: string): Promise<{ blob: Blob; filename: string }> {
  const token = await getAccessToken();
  const res = await fetch(`/svc/${service}${path}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, detailOf(text, res.statusText));
  }
  const match = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") || "");
  return { blob: await res.blob(), filename: match ? match[1] : "download" };
}

/** Save a downloaded file in the browser (an object URL that is released right after the click). */
export function saveFile({ blob, filename }: { blob: Blob; filename: string }): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** Memo lifecycle errors: the memo service's 409 sentences are written for users (state conflicts). */
export function describeMemoError(err: unknown): string {
  if (err instanceof ApiError && err.status === 409 && err.detail) return err.detail;
  return describeError(err);
}

// ─── Startup workspace (F04) ───────────────────────────────────────────────
export const founderApi = {
  consentDocuments: () => request<ConsentDocuments>("iam", "/v1/startup/consent-documents"),
  onboard: (body: { company_name?: string; accept_terms_version: string; accept_data_notice_version: string }) =>
    request<StartupWorkspace>("iam", "/v1/startup/onboard", { method: "POST", body: JSON.stringify(body) }),
  workspace: () => request<StartupWorkspace>("iam", "/v1/startup/workspace"),
  consent: (body: { accept_terms_version: string; accept_data_notice_version: string }) =>
    request<StartupWorkspace>("iam", "/v1/startup/consent", { method: "POST", body: JSON.stringify(body) }),
  deleteWorkspace: () =>
    request<{ status: string; users_removed: number }>("iam", "/v1/startup/workspace/delete", {
      method: "POST", body: JSON.stringify({ confirm: "DELETE" }) }),
  /** F05: feedback on the founder's own documents (founder admins; startup workspaces only). */
  improvementMemos: () => request<ImprovementMemo[]>("memo", "/v1/improvement-memos"),
  generateImprovementMemo: () => request<ImprovementMemo>("memo", "/v1/improvement-memos", { method: "POST" }),
  /** F06: plans, the review quota and Stripe-hosted checkout (no card data passes VC-OS). */
  plans: () => request<FounderPlans>("iam", "/v1/billing/plans"),
  checkout: (plan: "pro" | "launch") =>
    request<{ url: string }>("iam", "/v1/billing/checkout", { method: "POST", body: JSON.stringify({ plan }) }),
};

// ─── Financial ─────────────────────────────────────────────────────────────
export const financialApi = {
  kpis: (startupId: string) => request<any>("financial", `/v1/financial/${startupId}/kpis`),
  runway: (startupId: string) => request<any>("financial", `/v1/financial/${startupId}/runway`),
  anomalies: (startupId: string) => request<any[]>("financial", `/v1/financial/${startupId}/anomalies`),
  history: (startupId: string) => request<any>("financial", `/v1/financial/${startupId}/history`),
};

// ─── Risk ──────────────────────────────────────────────────────────────────
export const riskApi = {
  flags: (startupId: string) => request<any[]>("risk", `/v1/risk/${startupId}/flags`),
  compliance: (startupId: string) => request<any>("risk", `/v1/risk/${startupId}/compliance`),
};

// ─── Portfolio ─────────────────────────────────────────────────────────────
export const portfolioApi = {
  health: () => request<any[]>("portfolio", "/v1/portfolio/health"),
  alerts: () => request<any[]>("portfolio", "/v1/portfolio/alerts"),
  acknowledge: (startupId: string, alertId: string) =>
    request<any>("portfolio", `/v1/portfolio/${startupId}/alerts/acknowledge`, {
      method: "POST", body: JSON.stringify({ alert_id: alertId }),
    }),
};

// ─── Approvals ─────────────────────────────────────────────────────────────
export const approvalApi = {
  queue: (status = "pending") => request<ReviewItem[]>("approval", `/v1/queue?status=${encodeURIComponent(status)}`),
  approve: (id: string, comment?: string) =>
    request<any>("approval", `/v1/queue/${id}/approve`, { method: "POST", body: JSON.stringify({ comment }) }),
  reject: (id: string, comment?: string) =>
    request<any>("approval", `/v1/queue/${id}/reject`, { method: "POST", body: JSON.stringify({ comment }) }),
};

// ─── Documents (ingestion) ─────────────────────────────────────────────────
export const documentApi = {
  presign: (filename: string, contentType: string) =>
    request<PresignResponse>("ingestion", "/v1/upload/presign", {
      method: "POST", body: JSON.stringify({ filename, content_type: contentType }),
    }),
  confirm: (s3Key: string, sourceRef: string, replacesDocumentId?: string) =>
    request<ConfirmUploadResponse>("ingestion", "/v1/upload/confirm", {
      method: "POST", body: JSON.stringify({ s3_key: s3Key, source_type: "file_upload", source_ref: sourceRef,
                                             ...(replacesDocumentId ? { replaces_document_id: replacesDocumentId } : {}) }),
    }),
  /** F30-T14: latest version of each document (metadata only). */
  list: (page = 1) => request<DocumentList>("ingestion", `/v1/documents?page=${page}&page_size=20`),
  versions: (id: string) => request<DocumentInfo[]>("ingestion", `/v1/documents/${id}/versions`),
  jobs: (page = 1) =>
    request<{ items: IngestionJob[]; total: number; page: number; page_size: number }>(
      "ingestion", `/v1/ingestion/jobs?page=${page}&page_size=20`),
};

/** PUT the file to object storage at the presigned URL (no bearer token: the URL is the credential). */
export async function uploadToStorage(url: string, file: File, contentType: string): Promise<void> {
  const res = await fetch(url, { method: "PUT", body: file, headers: { "Content-Type": contentType } });
  if (!res.ok) throw new ApiError(res.status, "Upload to document storage failed.");
}

// ─── Workflows (agent runtime) ─────────────────────────────────────────────
export const workflowApi = {
  run: (body: { workflow_type: WorkflowType; startup_id: string; config: Record<string, unknown> }) =>
    request<WorkflowRun>("agent-runtime", "/v1/workflows/run", { method: "POST", body: JSON.stringify(body) }),
  status: (id: string) => request<WorkflowStatus>("agent-runtime", `/v1/workflows/${id}/status`),
  trace: (id: string) => request<TraceStep[]>("agent-runtime", `/v1/workflows/${id}/trace`),
};

// ─── Usage & cost (eval service, F19-NR-20; tenant admins only) ─────────────
export const usageApi = {
  weekly: (weeks = 12) => request<WeeklyUsageReport>("eval", `/v1/usage/weekly?weeks=${weeks}`),
};

// ─── Administration console (IAM, F29) ─────────────────────────────────────
export const adminApi = {
  users: () => request<TenantUsers>("iam", "/v1/tenant/users"),
  createUser: (body: { email: string; first_name: string; last_name: string; role: string }) =>
    request<CreatedUser>("iam", "/v1/tenant/users", { method: "POST", body: JSON.stringify(body) }),
  updateUser: (id: string, body: { role?: string; enabled?: boolean }) =>
    request<TenantUser>("iam", `/v1/tenant/users/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) }),
  removeUser: (id: string) => request<void>("iam", `/v1/tenant/users/${encodeURIComponent(id)}`, { method: "DELETE" }),
  settings: () => request<TenantSettings>("iam", "/v1/tenant/settings"),
  saveSettings: (body: Omit<TenantSettings, "updated_by" | "updated_at">) =>
    request<TenantSettings>("iam", "/v1/tenant/settings", { method: "PUT", body: JSON.stringify(body) }),
};

export const notificationApi = {
  list: () => request<NotificationList>("iam", "/v1/notifications"),
  markRead: (ids: string[] | null) =>
    request<{ marked: number }>("iam", "/v1/notifications/read", { method: "POST", body: JSON.stringify({ ids }) }),
};

export const platformApi = {
  tenants: () => request<PlatformTenant[]>("iam", "/v1/platform/tenants"),
  createTenant: (body: { tenant_id: string; display_name: string; plan: string; admin_email: string;
                         admin_first_name: string; admin_last_name: string }) =>
    request<CreatedTenant>("iam", "/v1/platform/tenants", { method: "POST", body: JSON.stringify(body) }),
  updateTenant: (id: string, body: { status?: "active" | "suspended"; plan?: string; display_name?: string }) =>
    request<PlatformTenant>("iam", `/v1/platform/tenants/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) }),
  usage: (weeks = 8) => request<PlatformUsage>("eval", `/v1/platform/usage/weekly?weeks=${weeks}`),
  /** Adds workspaces that have accounts but are missing from the registry (e.g. seeded by the realm file). */
  syncTenants: () => request<RegistrySync>("iam", "/v1/platform/tenants/sync", { method: "POST" }),
};

/** CSV of the platform cost report (authenticated download). */
export async function downloadPlatformUsageCsv(weeks = 12): Promise<Blob> {
  const token = await getAccessToken();
  const res = await fetch(`/svc/eval/v1/platform/usage/weekly.csv?weeks=${weeks}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new ApiError(res.status, "The cost export failed.");
  return res.blob();
}

/** For the administration console: its services return user-facing details for 404/409/422/502
 *  (e.g. "This is the workspace's only active admin…"); other errors use describeError. */
export function consoleError(err: unknown): string {
  if (err instanceof ApiError && [404, 409, 422, 502].includes(err.status) && err.detail) return err.detail;
  return describeError(err);
}
