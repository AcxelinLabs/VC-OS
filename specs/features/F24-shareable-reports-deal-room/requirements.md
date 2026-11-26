# F24 Report Export and Data-Room Pack — Requirements

**Status:** v0.2 (2026-11-23) · re-scoped (no data exchange between tenants; no hosted share links) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F24-PR-01 | Deal-room export (shareable link) | [doc: docs/CUSTOMER_PRESENTATION.md Slide 12] | Not built; **hosted links withdrawn 2026-11-23** — file export instead | product principle 6 |
| F24-PR-02 | Launch plan: data room + memo export | Slide 14 | Not built for founders; VC memo export Markdown/PDF implemented in F07 | specs/features/F07-memo-approval-export/tasks.md |
| F24-PR-03 | Memo export | memo service | Implemented (Markdown, PDF, JSON) 2026-11-22 | F07 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F24-NR-01 | WHEN a founder exports, THE SYSTEM SHALL include only the artifacts the founder selected, from the founder's own startup tenant. | Scope test |
| F24-NR-02 | Exported files SHALL carry a watermark (workspace, date) and no hidden metadata (author ids, internal ids, prompts). | Render + metadata test |
| F24-NR-03 | THE SYSTEM SHALL record each export (time, artifact ids, format) in the founder's own audit log without content. | Audit test |
| F24-NR-04 | THE SYSTEM SHALL NOT expose exported artifacts through any public or cross-tenant endpoint, and SHALL NOT send them anywhere. Delivery is a download by the signed-in founder. | Route inventory: no public endpoint; cross-tenant tests |
| F24-NR-05 | *(withdrawn 2026-11-23: share links with expiry/passcode/access log)* | — |
| F24-NR-06 | Files SHALL be delivered to the signed-in founder via short-lived presigned URLs from object storage (F17-T07 locally). | Presign test |
