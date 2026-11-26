# System Requirements — VC-OS

**Status:** Draft v0.1 (2026-11-14) · **Gate:** G1 not yet approved
Format: EARS ("WHEN/IF … THE SYSTEM SHALL …"). Each requirement is testable and traced to scope (`scope.md`) and to features (`features/_registry.md`).

## 1. Previous requirements (baseline) and their as-built status

Previous requirements are what earlier documents promised. Status is from code, not from those documents.

| ID | Previous requirement | Source | As-built status | Evidence | Carried into |
|---|---|---|---|---|---|
| SYS-PR-01 | Ingest any format (PDF, PPTX, XLSX, DOCX, URL, email, screenshot) | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #1] | Partial — parsers yes; no email/Drive clients, no OCR | [doc: docs/GAP_ANALYSIS.md §D1] | F11 |
| SYS-PR-02 | Entity extraction + knowledge graph | Slide 4 #2 | Implemented (Neo4j, not Neptune) | §E, §D10 | — |
| SYS-PR-03 | Private RAG with citations and tenant isolation | Slide 4 #3 | Implemented (Qdrant, not pgvector) | §A7, §E | F01 (cache key) |
| SYS-PR-04 | Configurable screening scorecard | Slide 4 #4 | Implemented | §E | F02 (injection) |
| SYS-PR-05 | Market intel incl. GitHub/HN/LinkedIn signals | Slide 4 #5 | Partial — Tavily only | §D7 | F12 |
| SYS-PR-06 | Financial normalization vs. stage benchmarks | Slide 4 #6 | Partial — hardcoded thresholds | §D6 | F10 |
| SYS-PR-07 | IC memos with citations + approval workflow | Slide 4 #7 | Partial — no approval endpoint | §D2 | F07 |
| SYS-PR-08 | Continuous risk scanning | Slide 4 #8 | Partial — one-shot | §D8 | F13 |
| SYS-PR-09 | Portfolio health + alerts | Slide 4 #9 | Implemented | §E | — |
| SYS-PR-10 | Decision audit trail with documents; notifications | Slide 4 #10 | Partial — no document links; notifications are a placeholder | §D3, §D4 | F08 |
| SYS-PR-11 | Multi-step agents with human checkpoints | Slide 4 #11 | Partial — no checkpoints | §D5 | F09 |
| SYS-PR-12 | SSO, RBAC, per-firm isolation, Postgres RLS | Slide 4 #12 | Partial — RBAC/ABAC yes; **no RLS** | §A11 | F01 |
| SYS-PR-13 | Outcome tracking that improves scoring | Slide 4 #13 | Not implemented — eval is RAG-quality only | §D9 | F03 |
| SYS-PR-14 | Startup self-service tier | Slides 7–8, 12 | Not implemented | §B | F04–F06 |
| SYS-PR-15 | Bedrock Guardrails (prompt injection, PII) | Appendix B; [doc: docs/AWS_DEPLOYMENT.md §9] | Not implemented — no guards in code | [code: grep 2026-11-14, see `steering/tech.md`] | F02 |
| SYS-PR-16 | Tenant isolation at DB, storage and app layers | Appendix B; AWS_DEPLOYMENT §5 | Partial — app-layer filters only | §A11 | F01 |
| SYS-PR-17 | GDPR erasure via tenant-prefix delete + row purge | Appendix B | `[UNVERIFIED]` — no erasure endpoint audited | — | F01 (F01-T11) |
| SYS-PR-18 | Task-based model routing (cheap → local/Haiku, analysis → Sonnet, IC memo → Opus) | [doc: docs/AWS_DEPLOYMENT.md §9, §13.3] | Implemented as fixed routing; no persona, permission or data-class input | [code: shared/llm/client.py:52-59] | F19 |
| SYS-PR-19 | Observability: logs, metrics, tracing, LLM trace inspection (Langfuse) | [doc: docs/AWS_DEPLOYMENT.md §11] | Partial — OTel setup exists; Langfuse container not wired to code | [code: shared/utils/tracing.py:12-25] [code: grep 2026-11-14] | F21 |

All `§` references above are to `docs/GAP_ANALYSIS.md` unless stated.

## 2. New system requirements

| ID | Requirement (EARS) | Acceptance criterion | Feature |
|---|---|---|---|
| SYS-NR-01 | THE SYSTEM SHALL enforce tenant isolation at the database layer so that a query without a tenant filter still returns only the current tenant's rows. | Deliberately unfiltered SELECT under tenant A returns 0 rows of tenant B (test) | F01 |
| SYS-NR-02 | IF a request or event carries no valid tenant context, THEN THE SYSTEM SHALL return no tenant data (fail closed). | Tests for missing claim, missing event `tenant_id`, missing session context | F01 |
| SYS-NR-03 | THE SYSTEM SHALL scope every store (Postgres, Qdrant, Neo4j, Redis, object storage, logs, traces, eval data) by tenant. | Per-store isolation test exists and passes | F01 |
| SYS-NR-04 | WHEN any LLM call is made, THE SYSTEM SHALL pass it through a single guarded chokepoint in `shared/llm`, including embeddings. | CI check: no provider calls outside `shared/llm` | F02 |
| SYS-NR-05 | THE SYSTEM SHALL treat all ingested and retrieved content as untrusted data and SHALL NOT let it change system instructions, scoring rules or tool use. | Adversarial injection set: 0 successful score manipulations | F02 |
| SYS-NR-06 | THE SYSTEM SHALL NOT send C4 data to any LLM and SHALL NOT write C3/C4 data to logs or traces. | PII/PHI leakage tests: 0 findings | F02 |
| SYS-NR-07 | WHEN LLM context is assembled, THE SYSTEM SHALL include only items whose `tenant_id` equals the request tenant. | Canary-token test: 0 cross-tenant canaries in prompts or outputs | F02 |
| SYS-NR-08 | WHEN AI output states a fact about a deal, THE SYSTEM SHALL cite a same-tenant source or mark the statement unsupported. | Faithfulness score ≥ agreed threshold `[DECISION NEEDED]` on golden set | F02 |
| SYS-NR-09 | THE SYSTEM SHALL record every authorization decision, guard decision and cross-boundary admin action in an audit log without content or PII. | Audit records present for each event type | F01, F02, F08 |
| SYS-NR-10 | THE SYSTEM SHALL run unit, integration and tenant-isolation tests on every change before merge. | CI configuration exists and blocks merge on failure | SYS-T01 |
| SYS-NR-11 | WHEN product documentation states a capability, THE SYSTEM's documentation SHALL reference the code or test that proves it. | Evidence-auditor pass on every doc change (G6) | All |
| SYS-NR-12 | THE SYSTEM SHALL learn from deal outcomes only within the tenant that recorded them; there is no aggregate or cross-tenant scheme (owner decision 2026-11-23, SYS-D-01). | F03 tests: a model/rubric of tenant A is unchanged by tenant B's outcomes | F03 |
| SYS-NR-13 | WHEN any agent or service needs a model, THE SYSTEM SHALL choose it by policy from persona, role, tenant plan, tenant AI policy, task type and data class, and SHALL deny requests no policy rule allows. | Table-driven policy tests; deny-by-default test | F19 |
| SYS-NR-14 | THE SYSTEM SHALL support both self-hosted open-source models and API-key licensed models, with keys held only in server-side secret storage. | Catalog with both kinds; key-leak scan of logs/traces | F19 |
| SYS-NR-15 | WHEN an agent workflow runs, THE SYSTEM SHALL execute it as a graph whose every step carries the run's tenant, persona and permissions, and whose tools are limited to that workflow's allow-list. | F20 parity + scope tests | F20 |
| SYS-NR-16 | THE SYSTEM SHALL emit a content-free trace span for every model call, routing decision, guard decision and agent step, tagged by tenant. | Trace capture test | F21 |
| SYS-NR-17 | THE SYSTEM SHALL keep a versioned inventory of agents, prompts, models, tools and policies, and SHALL require evaluation evidence and human approval before any of them changes in production. | Change without eval record is blocked in CI | F21 |
| SYS-NR-18 | THE SYSTEM SHALL NOT transfer, share, expose or feed any data of a startup tenant to a VC tenant, or of a VC tenant to a startup tenant, through any feature, agent, tool, store, event, notification, matcher, benchmark, evaluation set or training job (owner decision 2026-11-23). | Cross-class isolation suite: 0 rows, chunks, vectors, graph nodes, cache entries, events or prompt items of the other tenant class; injected "share with VC/founder" requests refused and audited | F01, F02, F31 |
| SYS-NR-19 | WHEN a VC user receives a founder's materials outside VC-OS, THE SYSTEM SHALL accept them only as a manual upload by that VC user into the VC tenant, processed as new untrusted content with all ingestion scans. | Ingestion tests; no import-from-tenant route exists (route inventory) | F31, F02 |
| SYS-NR-20 | WHERE a VC user chooses, THE SYSTEM SHALL let that user send the founder an e-mail with questions and evaluation outcomes that the user wrote or reviewed; nothing is sent without that explicit action, and the e-mail goes to an address the user enters. | E-mail send test (real SMTP/SES), audit record without content | F31 (needs SMTP/SES — F29 D4) |
| SYS-NR-21 | WHEN a founder receives such an e-mail, THE SYSTEM SHALL accept its content in the startup tenant only as a manual upload or entry by the founder, processed as new untrusted content. | Ingestion tests in a startup tenant | F31 |

## 3. Conflicts and decisions
| ID | Conflict | Options | Status |
|---|---|---|---|
| SYS-D-01 | Slide 11 cross-tenant learning vs. SYS-NR-12 | (a) per-tenant only; (b) opt-in aggregate with k-anonymity | **Resolved 2026-11-23 (owner): (a) per-tenant only**, and a VC tenant's outcomes never feed a startup tenant's models |
| SYS-D-02 | Startup decks offered to VCs (Slide 11) vs. tenant boundary | needs a consent spec | **Resolved 2026-11-23 (owner): no in-platform sharing.** Founders e-mail materials themselves; VC users upload them manually; VC users may e-mail questions and outcomes, which founders upload manually (SYS-NR-18…21, F31) |
| SYS-D-03 | Faithfulness / injection thresholds for release | set from a measured baseline (F02-T02) | Pending baseline |
