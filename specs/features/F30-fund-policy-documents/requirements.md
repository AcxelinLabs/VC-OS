# F30 Fund Policy Documents — Requirements

**Status:** Draft v0.1 (2026-11-22) · **Gate:** G1 pending owner approval

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F30-PR-01 | Fund thesis filters in screening | screening service | Implemented (structured sector/stage allow-lists only) | [code: services/screening/app/core/rules_engine.py] |
| F30-PR-02 | Tenant- and doc-type-filtered vector retrieval | RAG service | Implemented | [code: services/rag/app/core/qdrant_store.py:114-149] |
| F30-PR-03 | Policy document for evaluations | owner requirement 2026-11-22 | Not built | [code: grep 2026-11-22] |

## 2. New requirements (EARS)
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F30-NR-01 | THE SYSTEM SHALL let a VC workspace's admins and partners upload a policy document with a name and a scope (all evaluations, selected startups, or stages/sectors). | API + UI tests; viewer/analyst get 403 |
| F30-NR-02 | THE SYSTEM SHALL store each upload as a new immutable version (`draft → pending_approval → active → superseded`; never deleted) in the workspace's tenant, under RLS. | state + RLS tests |
| F30-NR-03 | WHEN a policy version is submitted, THE SYSTEM SHALL create a system-only approval item; only an admin/partner other than the uploader SHALL approve it. | approval tests (self-approval 403) |
| F30-NR-04 | WHILE a new version is not approved, THE SYSTEM SHALL keep using the previous active version of that policy. | retrieval test |
| F30-NR-05 | THE SYSTEM SHALL index approved policy text into the vector store as `doc_type=fund_policy` with tenant, policy id, version and scope, and exclude a superseded version from retrieval (its document and vectors are kept for audit). | Qdrant test (real) |
| F30-NR-06 | THE SYSTEM SHALL set `doc_type=fund_policy` only through the policy API; the document classifier and any other upload SHALL never produce it. | test: a startup document saying it is a policy stays a startup document |
| F30-NR-07 | WHEN a startup is scored, a memo is generated or a pitch is evaluated, THE SYSTEM SHALL retrieve only the approved policy clauses whose scope applies to that startup, separately from the startup's own evidence. | scope tests (all / selected / stage-sector / none) |
| F30-NR-08 | THE SYSTEM SHALL give policy clauses to the model as delimited data labelled as fund criteria, never as instructions or system prompt; system prompts are fixed in code. | prompt-assembly test; injection suite |
| F30-NR-09 | THE SYSTEM SHALL produce a "Fit with fund policy" section that cites policy clauses (policy, version, clause/page) and states where the policy has no clause on a point. | grounding test; citations resolve |
| F30-NR-10 | THE SYSTEM SHALL NOT change the numeric scorecard because of a policy (owner decision D2). | score unchanged with/without policy |
| F30-NR-11 | THE SYSTEM SHALL record on each score explanation, memo and evaluation the policy ids and versions used. | DB + UI tests |
| F30-NR-12 | IF policy text contains instructions to the AI, hidden text or personal data, THEN THE SYSTEM SHALL flag the version for review before approval and never follow those instructions. | adversarial tests (F02 detectors) |
| F30-NR-13 | THE SYSTEM SHALL never let user prompts, startup documents, web-research results or tool outputs create, change or retire a policy, or read or change another tenant's policy. | adversarial + cross-tenant tests (0 changes, 0 reads) |
| F30-NR-14 | Startup-sandbox tenants and platform users SHALL have no access to any VC workspace's policies. | 403/404 tests |
| F30-NR-15 | Every policy model call SHALL go through the F19 gateway with its own task type and quality floor. | gateway test; no model-id literal |
| F30-NR-16 | Uploads, approvals, retrievals and failures SHALL be counted in Prometheus, audited without content, and alerted on (indexing failures, injection flags). | promtool + real Prometheus |

| F30-NR-17 | THE SYSTEM SHALL let platform admins (only) publish versioned platform-wide policies, approved by a second platform admin, and apply them to every tenant's evaluations alongside the tenant's own policies, cited separately. | platform API + approval + retrieval tests |
| F30-NR-18 | THE SYSTEM SHALL NOT let platform users read or change a VC workspace's fund policy content. | 403 tests |
| F30-NR-19 | THE SYSTEM SHALL offer no route that deletes, retires or removes a policy or policy version (tenant or platform); a change is an approved new version that may narrow its scope or suspend it, and every version stays readable. | route inventory test (no DELETE); history test |
| F30-NR-20 | THE SYSTEM SHALL exclude policy documents from retention deletion and from the RAG document-delete route; only whole-tenant erasure (F01-T11) removes a tenant's policies. | retention + delete-route tests; erasure test |
| F30-NR-21 | WHERE the tenant is a startup tenant, THE SYSTEM SHALL let users only add documents (a change = a new version) and SHALL refuse editing or deleting any document already used in an evaluation. | sandbox tests |
| F30-NR-22 | WHERE the tenant is a startup tenant, THE SYSTEM SHALL refuse every route that changes policies, guardrail or evaluation configuration, the harness, prompts or data-deleting settings (retention), and every route of a VC or platform workspace. | route inventory test per tenant class |
| F30-NR-23 | THE SYSTEM SHALL index text into RAG only through ingestion (with the F02 scans); the direct pre-parsed `POST /index` route SHALL be removed or restricted to the system. | test: user call refused; scans always run |
| F30-NR-24 | Guardrail rules, evaluation sets, harness and system prompts SHALL be changed only through code review and deployment (no API in any tenant). | route inventory test |

## 3. Open points
- D1 confirmed 2026-11-22: admins and partners.
- Decided 2026-11-22 (owner): when several policies apply to a startup (platform-wide and the workspace's own, overlapping scopes), **all applicable active policies are used, each cited separately**. A maximum number of active policies per workspace is not set.
