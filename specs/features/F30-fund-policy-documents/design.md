# F30 Fund Policy Documents — Design

**Status:** Draft v0.1 (2026-11-22) · **Gate:** G2 pending (after G1). Code references marked `[verify in T01]` are to be confirmed against the code before implementation.

## 1. Flow
```
Admin/partner ── Settings ▸ Fund policies ── upload (presign → S3 → confirm, existing ingestion path)
   └► ingestion: parse + F02 scans (injection, hidden text, PII) ; doc_type forced = fund_policy ONLY on this route
   └► policy record (version n, status pending_approval, scope) ─► vc.approval.requested (activate_fund_policy)
Approval queue: a DIFFERENT admin/partner approves ─► vc.approval.decided
   └► policy service: version n → active (previous active version of the same policy → superseded, kept)
   └► vc.fund_policy.activated ─► RAG indexes chunks: payload {tenant_id, doc_type=fund_policy, policy_id, version, scope}
                                  superseded version's vectors marked inactive (payload), never deleted
Evaluation (screening explanation, memo section "policy_fit", pitch-evaluation agent tool)
   └► RAG /v1/retrieve: evidence query (doc_type != fund_policy, startup's documents)
   └► RAG /v1/policy-clauses: tenant + doc_type=fund_policy + active + scope matches startup (id, stage, sector)
   └► F19 gateway task "policy_fit" ; policy clauses in a delimited <fund_criteria> data block (untrusted), system prompt fixed in code
   └► grounding check: every policy claim cites policy/version/clause ; result records policy versions used
```

## 2. Components
| Component | Design |
|---|---|
| Owner service | **screening** (owns fund thesis/scorecards today) gets `fund_policies` + `fund_policy_versions` tables `[verify in T01]`; RLS; startup-sandbox tenants denied (`deny_startup_sandbox`). |
| Data model | `fund_policies(id, tenant_id, name, scope_kind[all|startups|filters], scope_startup_ids, scope_stages, scope_sectors, active_version)`; `fund_policy_versions(id, tenant_id, policy_id, version, document_id, status, uploaded_by, approved_by, approved_at, superseded_at, flags_json)`; check constraints on status/scope_kind. |
| API | `GET/POST /v1/fund-policies`, `POST /v1/fund-policies/{id}/versions` (upload confirm), `POST …/versions/{v}/submit`, `PATCH /v1/fund-policies/{id}/scope` (scope change or suspension = new version, new approval). **No DELETE or retire route** (D8). Platform-wide policies: same API under `/v1/platform/policies` for platform admins only (D6). Roles admin/partner (D1); reads for analysts/viewers. |
| Approval | new system-only action `activate_fund_policy`; approval gateway refuses when `decided_by == requested_by` (four-eyes, NR-03). |
| Ingestion | policy route sets `doc_type=fund_policy`; the classifier's label set excludes it (NR-06); F02-T06 injection/hidden-text scan → flags shown to the approver; C4 data → quarantine as today. |
| RAG | index payload adds `policy_id`, `policy_version`, `scope_*`; normal retrieval excludes `fund_policy`; new policy-clause retrieval with scope filter; superseded versions excluded by payload; policy documents refused by `DELETE /documents` and by retention (D8). |
| Prompt assembly | shared helper `policy_context(clauses)` → delimited, labelled data block passed via `guard.untrusted(...)`; no tenant text in system prompts (NR-08). |
| Consumers of policies | screening score explanation (text only, score unchanged — NR-10), memo section `policy_fit` (F07 lifecycle applies), agent tool `fund_policy_clauses` (read-only, allow-listed) for pitch evaluation (F20 when built; bespoke engine until then). |
| UI | Settings ▸ **Fund policies** (list, upload, scope editor with startup picker and stage/sector chips, versions and full history, status, flags, "publish new version" incl. suspend — no delete); approval-queue card for `activate_fund_policy` with flags and a link to the document; startup and memo pages show "Policy applied: <name> v<n>" and the policy-fit section with clause citations; loading/empty/error/permission-denied states. |
| Observability | `vcos_fund_policy_versions_total{status}`, `vcos_fund_policy_retrievals_total{outcome}`, `vcos_fund_policy_index_failures_total`, `vcos_fund_policy_flags_total{code}`; alerts on index failures and on flagged versions awaiting approval > 24 h; Grafana panels. |

## 3. Threats → controls
| Threat | Control |
|---|---|
| Policy text with "ignore previous instructions…" | data block, never instructions (NR-08); F02 injection detector flags before approval (NR-12); adversarial tests |
| Startup deck claiming to be the fund policy | `fund_policy` reserved to the policy route (NR-06); evidence retrieval excludes it |
| Web-research or tool output written as policy | no write path from agents/web research to policies (NR-13); agent tool is read-only |
| Cross-tenant policy read or overwrite | RLS + tenant filter in Qdrant + API tenant check; ids from other tenants → 404 (NR-13) |
| Self-approval / unreviewed change | system-only approval item; approver ≠ uploader (NR-03) |
| Prompt/system change via policy | system prompts in code only; no API changes them (F30-R-01) |
| Policy with personal data | F02 PII classification; C3 → self-hosted models only (F19 policy); C4 → quarantine |

## 4. Document versions and the startup add-only lock (F30-T14, 2026-11-23)
| Part | Design |
|---|---|
| Versions | `raw_documents.version_number`, `version_root_id` (first version), `previous_version_id` (FK, ON DELETE SET NULL); partial unique index `uq_raw_documents_successor`: a document has at most one successor, so versions form a line. Upload confirm takes `replaces_document_id`: it must be the caller's tenant's document (404 otherwise), the latest version (409), not a fund policy (409). Identical content creates no version (`skipped_duplicate`). |
| Stored original | ingestion writes the parsed bytes to `tenants/{t}/documents/{uuid}/{name}`, a key that no presigned upload URL points to, and removes the upload object. A later PUT to the old upload URL cannot change what was evaluated. |
| Retrieval | RAG indexes version n + 1, then marks version n's chunks `superseded_at` (Postgres), `superseded=true` (Qdrant payload) and removes them from BM25. Retrieval excludes superseded chunks; they stay readable (audit, existing citations). |
| DB lock | row triggers (`shared/db/document_protection.py`) on `raw_documents` and `document_chunks`: for startup-workspace rows, DELETE is refused, and so is any change to content or identity columns, except for `vcos_eraser` (whole-tenant erasure) and superusers. Processing columns (status, errors, superseded marker) may change; text that is still empty may be filled once. |
| Consumers | the RAG document-deleted consumer refuses startup-workspace events (metric `vcos_document_deletions_refused_total`). |
| API / UI | `GET /v1/documents` (latest versions; `add_only` for startup workspaces), `GET /v1/documents/{id}/versions`. These return metadata only, never text or storage keys. The Documents page has a version list, "Upload new version" (not offered for fund policies), and an add-only notice. |
