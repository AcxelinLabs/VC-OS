# F07 Memo Approval and Export — Requirements

**Status:** v0.2 (2026-11-22) · NR-09…NR-12 added; NR-06 clarified (edit → 409, explicit new draft)

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F07-PR-01 | Memo approval workflow | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #7] | Not implemented in memo service | [doc: docs/GAP_ANALYSIS.md §D2] |
| F07-PR-02 | Memo export | memo service | JSON only; other formats return 400 | §D2 |
| F07-PR-03 | Approval queue with approve/reject | approval service | Implemented | [code: frontend/src/lib/api.ts:70-82] |
| F07-PR-04 | Partners approve memos | Keycloak role description | Role exists | [code: infrastructure/keycloak/realm-export.json] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F07-NR-01 | THE SYSTEM SHALL track memo status `draft → pending_approval → approved \| rejected`, with version numbers. | State-machine tests |
| F07-NR-02 | WHEN an analyst submits a memo, THE SYSTEM SHALL create an approval review item of type `publish_memo` referencing memo id and version. | TC-GAP-D2-01 |
| F07-NR-03 | WHEN a partner or admin approves, THE SYSTEM SHALL mark that memo version approved and record approver and time. | TC-GAP-D2-02 |
| F07-NR-04 | IF a user without partner/admin role approves, THEN THE SYSTEM SHALL return 403 and leave status unchanged. | TC-GAP-D2-03 |
| F07-NR-05 | WHEN a memo is rejected, THE SYSTEM SHALL return it to draft with the reason. | TC-GAP-D2-04 |
| F07-NR-06 | Approved versions SHALL be immutable: an edit of a pending or approved memo returns 409, and a new draft (version + 1) is created only on explicit request. | TC-GAP-D2-05 (409 on edit); new-draft test |
| F07-NR-07 | THE SYSTEM SHALL export memos as Markdown and PDF including citations and a tenant-confidential footer. | Export tests |
| F07-NR-08 | Exports SHALL be accessible only to the memo's tenant. | Cross-tenant export test |
| F07-NR-09 | Approval review items for memos SHALL be created only by VC-OS from a memo submission; a user request to create one SHALL return 403. | queue API test |
| F07-NR-10 | IF a decision refers to a memo that is not pending approval or to another version, THEN THE SYSTEM SHALL ignore it, count it and leave the memo unchanged. | consumer tests |
| F07-NR-11 | WHEN a memo is approved or returned to draft, THE SYSTEM SHALL notify the submitter in-app with a fixed title. | consumer test + IAM notification |
| F07-NR-12 | Approval transitions, ignored decisions and exports SHALL be counted in Prometheus, with alerts for failing exports and ignored decisions. | promtool tests + real Prometheus |
