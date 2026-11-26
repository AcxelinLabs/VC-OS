# F08 Audit Trail and Notifications — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F08-PR-01 | Every decision captured with reasoning and the exact documents | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #10] | Partial — no document linkage | [doc: docs/GAP_ANALYSIS.md §D3] |
| F08-PR-02 | Notifications (DynamoDB Streams / SES email) | Slide 4 #10; [doc: docs/AWS_DEPLOYMENT.md §8] | Placeholder logger | §D4 |
| F08-PR-03 | Slack/email integrations for VCs | Slide 12 (3 days) | Not implemented | — |
| F08-PR-04 | Approval events on Kafka | `shared/events` | Schema + topic exist; no producer | [code: shared/events/schemas.py:52-59] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F08-NR-01 | WHEN a decision is recorded, THE SYSTEM SHALL store the ids and versions of the documents, memo and scorecard in the review item's context. | TC-GAP-D3-01 |
| F08-NR-02 | Decision records SHALL be append-only; corrections are new records referencing the original. | Update/delete rejected |
| F08-NR-03 | THE SYSTEM SHALL export a tenant's decision history with linked document references, for that tenant's partners/admins only. | TC-GAP-D3-02; cross-tenant test |
| F08-NR-04 | WHEN a review item is created or decided, THE SYSTEM SHALL publish `vc.approval.requested` / `vc.approval.decided`. | Kafka integration tests |
| F08-NR-05 | WHEN an approval is requested or a portfolio alert fires, THE SYSTEM SHALL notify configured recipients by email and/or Slack within 60 s. | TC-GAP-D4-01 |
| F08-NR-06 | IF delivery fails, THEN THE SYSTEM SHALL retry with backoff, dead-letter after the limit, and raise an operator alert. | TC-GAP-D4-02 |
| F08-NR-07 | Notifications sent outside VC-OS (Slack, email) SHALL contain only a title and a link by default; including deal details SHALL be a tenant-level opt-in. | Content tests |
| F08-NR-08 | Slack webhook URLs and SMTP credentials SHALL be stored as per-tenant secrets and used only for that tenant. | Isolation test |
