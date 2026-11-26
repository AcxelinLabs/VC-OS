// ─── Auth ──────────────────────────────────────────────────────────────────
export interface User {
  sub: string;
  tenant_id: string;
  email: string;
  roles: string[];
  name: string;
}

// ─── Startups ──────────────────────────────────────────────────────────────
export interface Startup {
  id: string;
  name: string;
  sector: string;
  stage: string;
  geo: string;
  description: string;
  created_at: string;
}

export interface ScoreResult {
  id: string;
  startup_id: string;
  composite_score: number;
  dimension_scores: Record<string, number>;
  recommendation: "advance" | "watch" | "pass";
  strengths: string[];
  weaknesses: string[];
  explanation: string;
  scored_at: string;
}

export interface RankedStartup {
  startup: Startup;
  latest_score: ScoreResult | null;
  composite_score: number;
  recommendation: string;
}

// ─── Memos (memo service MemoResponse) ─────────────────────────────────────
export interface MemoCitation {
  claim: string;
  source_document: string;
  source_chunk_id: string;
  page_number: number | null;
  confidence: number;
  source_document_id?: string | null;
  /** The source document was deleted under the workspace's retention period (F29-NR-16). */
  source_deleted?: boolean;
}

/** One grounded section (F02-T09): content carries [n] citation markers and [unsupported] labels. */
export interface MemoSection {
  content: string;
  citations: MemoCitation[];
  unsupported: string[];
}

export interface Memo {
  id: string;
  startup_id: string;
  title: string;
  status: string;
  sections: Record<string, MemoSection>;
  recommendation: "advance" | "watch" | "pass" | null;
  composite_score: number | null;
  current_version: number;
  created_at: string;
  review_required: boolean;
  guard_flags: string[];
  context_status: Record<string, string>;
  // F07 approval lifecycle (user ids; reason = reviewer's comment when returned to draft)
  submitted_version?: number | null;
  submitted_by?: string | null;
  submitted_at?: string | null;
  approved_version?: number | null;
  approved_by?: string | null;
  approved_at?: string | null;
  last_decision?: "approved" | "rejected" | "revision_requested" | null;
  last_decision_by?: string | null;
  last_decision_at?: string | null;
  last_decision_reason?: string | null;
}

// ─── Financial ─────────────────────────────────────────────────────────────
export interface FinancialSnapshot {
  id: string;
  startup_id: string;
  arr: number | null;
  mrr: number | null;
  burn_rate: number | null;
  runway_months: number | null;
  cash_on_hand: number | null;
  cac: number | null;
  ltv: number | null;
  ltv_cac_ratio: number | null;
  gross_margin: number | null;
  burn_multiple: number | null;
  snapshot_date: string;
}

export interface Anomaly {
  id: string;
  anomaly_type: string;
  severity: "low" | "medium" | "high" | "critical";
  description: string;
  metric_name: string;
  detected_at: string;
}

// ─── Risk ──────────────────────────────────────────────────────────────────
export interface RiskFlag {
  id: string;
  flag_type: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  description: string;
  remediation: string | null;
  resolved: boolean;
}

// ─── Portfolio ─────────────────────────────────────────────────────────────
export interface HealthScore {
  startup_id: string;
  startup_name: string;
  overall_score: number;
  dimensions: Record<string, number>;
  scored_at: string;
}

export interface PortfolioAlert {
  id: string;
  startup_id: string;
  alert_type: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  description: string;
  acknowledged: boolean;
}

// ─── Approvals ─────────────────────────────────────────────────────────────
export interface ReviewItem {
  id: string;
  entity_id: string;
  entity_type: string;
  action_type: string;
  status: "pending" | "approved" | "rejected" | "revision_requested" | "expired";
  priority: number;
  title: string;
  description: string;
  context_json: Record<string, unknown> | null;
  assigned_roles: string[];
  requested_by: string;
  created_at: string;
}

export interface Decision {
  id: string;
  review_item_id: string;
  decision: "approved" | "rejected" | "revision_requested";
  decided_by: string;
  comment: string | null;
  decided_at: string;
}

// ─── Documents (ingestion) ─────────────────────────────────────────────────
export interface PresignResponse {
  upload_url: string;
  s3_key: string;
  expires_in: number;
}

/** Result of /v1/upload/confirm. status: completed | quarantined | failed. */
export interface ConfirmUploadResponse {
  job_id: string;
  document_id: string | null;
  status: "completed" | "quarantined" | "failed" | "skipped_duplicate" | "rejected_malware" | "scan_unavailable" | string;
  message: string;
  content_flags: string[];
  version_number?: number | null;
  previous_version_id?: string | null;
}

/** F04: the founder's startup workspace. */
export interface StartupWorkspace {
  tenant_id: string;
  display_name: string;
  role: "admin" | "viewer";
  consent_current: boolean;
  terms_version: string;
  data_notice_version: string;
}

export interface ConsentDocuments {
  terms_version: string;
  data_notice_version: string;
}

/** F30-T14: document metadata (no text, no storage key). */
export interface DocumentInfo {
  id: string;
  file_name: string;
  file_type: string;
  doc_type: string;
  status: string;
  version_number: number;
  version_root_id: string | null;
  previous_version_id: string | null;
  has_newer_version: boolean;
  created_at: string;
}

export interface DocumentList {
  items: DocumentInfo[];
  total: number;
  page: number;
  page_size: number;
  /** Startup workspaces: documents can only be added (a change is a new version). */
  add_only: boolean;
}

export interface IngestionJob {
  id: string;
  document_id: string | null;
  status: string;
  error: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

// ─── Workflows (agent runtime) ─────────────────────────────────────────────
export type WorkflowType = "startup_intake" | "full_diligence" | "portfolio_health" | "market_scan";

export interface WorkflowRun {
  id: string;
  workflow_type: WorkflowType;
  status: string;
  startup_id: string | null;
  config_json: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
  created_at: string;
}

export interface WorkflowStatus {
  id: string;
  workflow_type: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled" | string;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
}

/** One agent step (agent-runtime ExecutionTraceRead); action "blocked" = refused by the agent guard. */
export interface TraceStep {
  id: string;
  workflow_id: string;
  agent_name: string;
  step_index: number;
  action: string;
  input_summary: string;
  output_summary: string;
  tokens_used: number;
  duration_ms: number;
  timestamp: string;
}

/** Tenant usage & cost (eval service /v1/usage/weekly, F19-NR-20). Content-free figures. */
export interface UsageLine {
  key: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cache_write_tokens: number;
  cache_read_tokens: number;
  cost_usd: number;
}

export interface UsageWeek {
  week: string;
  week_start: string;
  in_progress: boolean;
  commercial_llm_cost_usd: number;
  tool_cost_usd: number;
  total_cost_usd: number;
  llm_calls: number;
  tool_calls: number;
  escalations: number;
  by_model: UsageLine[];
  by_purpose: UsageLine[];
}

export interface WeeklyUsageReport {
  tenant_id: string;
  currency: string;
  price_catalog_version: string;
  weeks: UsageWeek[];
}

// ─── Administration console (IAM /v1/tenant, /v1/notifications, /v1/platform — F29) ──────────
export interface TenantUser {
  id: string;
  email: string | null;
  first_name: string | null;
  last_name: string | null;
  role: string | null;
  enabled: boolean;
}

export interface TenantUsers {
  users: TenantUser[];
  assignable_roles: string[];
}

export interface CreatedUser {
  user: TenantUser;
  temporary_password: string;
}

export interface TenantSettings {
  ai_policy: "default" | "self_hosted_only";
  retention_days: number | null;
  web_research_enabled: boolean;
  monthly_budget_usd: number | null;
  version: number;
  updated_by?: string | null;
  updated_at?: string | null;
}

export interface AppNotification {
  id: string;
  kind: string;
  title: string;
  link: string | null;
  created_at: string;
  read: boolean;
}

export interface NotificationList {
  items: AppNotification[];
  unread: number;
}

export interface PlatformTenant {
  tenant_id: string;
  display_name: string;
  tenant_class: "vc_firm" | "startup" | string;
  plan: string;
  status: "active" | "suspended" | string;
  created_at: string;
  created_by: string;
}

/** F05: a founder's improvement memo (sections in fixed order; citations point to the founder's own pages). */
export interface ImprovementSection {
  content: string;
  citations: { claim: string; source_document: string; source_chunk_id: string; page_number: number | null }[];
  unsupported: string[];
}
export interface ImprovementMemo {
  id: string;
  title: string;
  kind: "improvement";
  status: string;
  sections: Record<string, ImprovementSection>;
  created_at: string;
  review_required: boolean;
  guard_flags: string[];
  context_status: { rag?: string; excerpts?: number; documents?: number };
  current_version: number;
}

/** F06: founder plans and the rolling-window review quota. */
export interface FounderPlan {
  key: string;
  title: string;
  mode: "free" | "subscription" | "one_time" | string;
  amount_usd: number | null;
  limit: number | null;
  purchasable: boolean;
}
export interface FounderPlans {
  current: string;
  window_days: number;
  plans: FounderPlan[];
  quota: { used: number; limit: number; remaining: number; resets_at: string | null };
}

export interface RegistrySync {
  added: PlatformTenant[];
  already_registered: number;
  skipped_invalid: number;
}

export interface CreatedTenant {
  tenant: PlatformTenant;
  admin: TenantUser;
  temporary_password: string;
}

export interface PlatformTenantWeek {
  week: string;
  commercial_llm_cost_usd: number;
  tool_cost_usd: number;
  total_cost_usd: number;
  llm_calls: number;
  tool_calls: number;
}

export interface PlatformUsage {
  weeks: string[];
  current_week_in_progress: boolean;
  total_cost_usd: number;
  tenants: { tenant_id: string; total_cost_usd: number; weeks: PlatformTenantWeek[] }[];
}
