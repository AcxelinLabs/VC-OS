# F07 Memo Approval and Export — Design

**Status:** v0.2 (2026-11-22) · supersedes Draft v0.1 (2026-11-15). Decisions taken in v0.2 are marked **[D-n]**.

## 1. As-built before F07 (verified 2026-11-22, F07-T01)
- Memo service: `status` column defaults to `draft` and is never changed; `PUT /v1/memos/{id}` edits any memo; `POST /v1/memos/{id}/export` accepts only `json` (400 otherwise) [code: services/memo/app/api/router.py].
- Approval service: review items, role-checked decisions (403 when the user holds none of `assigned_roles`, 409 when not pending) [code: services/approval/app/core/approval_gateway.py]; every decision is published as `ApprovalDecidedEvent` on `vc.approval.decided` before the request commits [code: services/approval/app/api/queue.py `_publish_decision`]. `publish_memo` is an allowed action type, but any user could create such an item through `POST /v1/queue`.
- `ApprovalRequestedEvent` / `vc.approval.requested` existed but had no producer or consumer [code: grep 2026-11-22].
- Notifications: fixed templates per kind in IAM, recipient by role or by user id (`recipient_sub`) [code: services/iam/app/core/notifications.py].

## 2. Components
| Component | Design |
|---|---|
| Memo model (T02) | new columns `submitted_version`, `submitted_by`, `submitted_at`, `approved_version`, `approved_by`, `approved_at`, `last_decision`, `last_decision_by`, `last_decision_at`, `last_decision_reason`; check constraint `status IN ('draft','pending_approval','approved')`. Migration in the memo service; RLS already covers `memos` (F01). |
| State machine (T02) | `app/core/approval_state.py`, pure functions: `submit`, `apply_decision`, `assert_editable`, `start_new_draft`. `draft → pending_approval` (submit) · `pending_approval → approved` (approved) · `pending_approval → draft` (rejected / revision requested, with reason) · `approved → draft` only through **new draft** (version + 1). |
| Submit (T03) | `POST /v1/memos/{id}/submit` (analyst, partner or admin). Sets `pending_approval`, publishes `ApprovalRequestedEvent` on `vc.approval.requested` **before commit** (publish failure → 503, nothing saved — same rule as `_publish_decision`). |
| Review item (T03) | approval consumer `memo_approval_consumer.py` creates the `publish_memo` item (entity `memo`, context `{version, review_required, codes}`, roles `partner`,`admin`), idempotent per memo + version, and notifies the roles (`review_assigned`). **[D-1]** `publish_memo` becomes a system-only action: `POST /v1/queue` refuses it (403), so no user can forge an approval item for a memo. |
| Decision (T04) | partners/admins decide in the existing approval queue (F07-R-01: one approval system). `ApprovalDecidedEvent` gains `entity_version` (from the item context) and `comment` (≤ 2000 chars). Memo consumer `approval_decided_consumer.py` (group `memo-approval-decided`) applies only `publish_memo` decisions whose version equals the submitted version of a memo still `pending_approval`; anything else is ignored and counted (`reason` label), never applied. The submitter is notified (`memo_approved` / `memo_returned`, by user id, fixed titles). |
| Edits (T02) | `PUT /v1/memos/{id}` returns **409** when the memo is `pending_approval` or `approved` (TC-GAP-D2-05). `POST /v1/memos/{id}/new-draft` (analyst, partner, admin) turns an approved memo into draft version n + 1; the approved version stays in `memo_versions` and in `approved_version`. |
| Export (T05) | `GET /v1/memos/{id}/export?format=md|pdf|json[&version=n]` returns a file (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`). `version` exports a saved snapshot from `memo_versions`. The old `POST …/export` stays for JSON and now accepts the same formats. Renderer `app/core/export.py`: title, approval line (approved version/approver/date or **DRAFT — not approved**), recommendation, guard-review notice, sections, per-section sources exactly as stored (F07-R-03) incl. "source deleted under retention", footer `Confidential — workspace <tenant_id>` on every page. **[D-2]** PDF library: **ReportLab** (BSD licence, pure Python, no system libraries). **[D-3]** PDF font: DejaVu Sans installed in the memo image (`fonts-dejavu-core`) for non-Latin text; ReportLab's bundled Vera is the fallback where DejaVu is absent (local test runs), logged once. **[D-4]** Markdown export escapes HTML (`<`, `>`, `&`) in all model-written and user-written text, so opening the file in a Markdown viewer cannot run markup. DOCX remains out of scope (owner decision open). |
| Frontend (T06) | memo page: status badge, approval line, reason after rejection, **Submit for approval** / **Start a new draft** buttons, **Export** (Markdown, PDF) with loading/error states; review-item card links `publish_memo` items to the memo; notifications page shows the two new kinds. |
| Observability (T07) | metrics `vcos_memo_approval_transitions_total{transition}`, `vcos_memo_decisions_ignored_total{reason}`, `vcos_memo_exports_total{format,outcome}`; alerts `VcosMemoExportFailing`, `VcosMemoDecisionsIgnored` (promtool tests). |

## 3. Threats
| Threat | Control |
|---|---|
| Approval by wrong role | approval gateway role check (403), memo endpoints never decide |
| Forged approval item | `publish_memo` system-only in the queue API [D-1]; consumer checks version + `pending_approval` |
| Stale or replayed decision | version must equal `submitted_version`; memo must be `pending_approval`; idempotent |
| Tampering after approval | 409 on edit; new draft increments the version; approved snapshot kept |
| Cross-tenant export | tenant-bound session (RLS) + `tenant_id` filter → 404 |
| Markup injection in exports | HTML escaped in Markdown; ReportLab paragraphs get escaped text |
| Model approves/publishes | no model call in any F07 path (F07-R-02) |

**Traceability:** NR-01, NR-06 → T02 · NR-02 → T03 · NR-03–05 → T04 · NR-07, NR-08 → T05 · UI → T06 · observability → T07
