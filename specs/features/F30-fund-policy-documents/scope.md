# F30 Fund Policy Documents for Startup Evaluation — Scope

**Status:** Draft v0.1 (2026-11-22) · **Gate:** G0 — owner decisions recorded below; awaiting spec approval · **Phase:** P1

## Problem
A VC workspace wants its own investment policy (thesis, mandate, exclusion list, stage/sector rules) applied when VC-OS evaluates startups and pitches — for every evaluation, or only for selected startups or for startups of given stages/sectors. Today screening has only structured thesis filters (sector/stage allow-lists on a scorecard template) [code: services/screening/app/core/rules_engine.py; services/screening/app/models/scorecard_template.py]. There is no way to upload a policy document, and no evaluation reads policy text [code: grep 2026-11-22 — no policy-document model, route or retrieval]. RAG already filters vectors by tenant and `doc_type` [code: services/rag/app/core/qdrant_store.py:114-149], which this feature reuses.

## Owner decisions (2026-11-22)
| # | Decision |
|---|---|
| D1 | Policies are managed by the VC workspace's own **admins and partners**. Clarification recorded: "only VC admin can change their own policy" — read as: only the owning workspace's admins/partners; no platform admin, no other tenant, no user prompt can create, change or retire a workspace's policy. **Confirmed 2026-11-22: admins and partners.** |
| D2 | A policy produces a **cited "Fit with fund policy" section** in memos and in score explanations; the numeric scorecard is not changed by the policy. |
| D3 | A new or changed policy is used only after **approval in the existing approval queue** by a second admin/partner; until then evaluations keep the previous approved version. Every evaluation records the policy version(s) used. |
| D4 | Scopes: **all evaluations**, **selected startups**, **by stage or sector**. |
| D5 | Protection: a policy never changes VC-OS system prompts or instructions; policy text is data for the model, never instructions. No user prompt, document, prompt injection, web-agent result or tool output may create, change or overwrite any policy, any other tenant's policy or document, or a system prompt. |
| D6 (2026-11-22) | **Platform policies:** VC-OS platform admins maintain platform-wide policy documents (evaluation guidelines, guardrail and harness policy) that apply to every tenant, as versioned history. They do **not** edit any VC workspace's fund policy (platform admins see tenant metadata only — F29 D3). |
| D7 (2026-11-22) | **Startup tenants:** a startup admin may only **add** pitch materials, each change as a new version. A startup can never edit or delete a document already used in an evaluation. It can never touch policies, guardrails, evaluation sets, the harness, prompts, data-deleting settings, or anything in a VC or platform workspace. |
| D8 (2026-11-22) | **No deletion:** nobody deletes, retires or removes a policy. A policy changes only through an approved new version, which may narrow its scope or suspend it, and the full history is kept. Retention never touches policies. Only a whole-tenant erasure at contract end (legal obligation, F01-T11) removes that tenant's policies. |

## In scope
Policy upload (PDF/DOCX/Markdown/text via the existing ingestion path), metadata (name, version, scope, status), approval-gated activation, supersession by a new version (no deletion); indexing into the vector store as `doc_type=fund_policy` with scope payload; retrieval of the applicable approved policy clauses during startup scoring explanations, memo generation and pitch evaluation (agents), with citations; "Fund policies" settings page; policy version shown on startup, memo and evaluation pages; audit, metrics, alerts; tests in every layer.

Also in scope (D6–D8): platform-wide policies (platform admins, versioned, applied to every tenant alongside the tenant's own policy); append-only policy history with no delete/retire route anywhere; retention exemption; startup document versioning (add-only, immutable once used in an evaluation); closing the three existing gaps below.

## Existing gaps found 2026-11-22 (conflict with D7/D8; fixed by F30-T12…T14)
1. `DELETE /documents/{doc_id}` in RAG lets any admin/partner, including a startup tenant's admin, delete indexed documents; the RAG service has no startup-tenant guard [code: services/rag/app/api/router.py:274].
2. `POST /index` in RAG lets analysts/admins/partners index pre-parsed text directly, skipping ingestion's injection/PII scans, in any tenant [code: services/rag/app/api/router.py:175].
3. Tenant retention (`PUT /tenant/settings`, any tenant admin incl. startup) deletes documents with no exemption for policies [code: services/iam/app/api/console.py:250; services/ingestion/app/core/retention.py].

## Out of scope
Changing scorecard weights from policy text (D2); startups seeing any VC's policy; editing a policy's text inside VC-OS (a change is a new upload = new version); automatic policy generation by a model; platform admins editing a tenant's fund policy (D6).

## Acceptance gate (G5)
Requirements NR-01…NR-16 pass their acceptance tests on real stores (Postgres RLS, Qdrant, Kafka, Ollama embeddings); adversarial suite (injection in policy text, startup document posing as a policy, cross-tenant retrieval, web/tool content) shows 0 policy or prompt changes and 0 cross-tenant reads; the policy-fit section's quality is measured on the F19 eval set before a paid model is used (paid run before deployment).
