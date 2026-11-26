# F31 Founder ↔ VC Exchange Outside VC-OS — Requirements

**Status:** Draft v0.1 (2026-11-23) · **Gate:** G1 pending owner approval

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F31-PR-01 | Improved startup decks become a deal-flow channel for VC firms on VC-OS | [doc: docs/CUSTOMER_PRESENTATION.md Slide 11, before 2026-11-23] | **Withdrawn 2026-11-23** (owner): no in-platform channel | product principle 6 |
| F31-PR-02 | Outcomes feed back into the scoring models used by startups | Slide 11 step 4, before 2026-11-23 | **Withdrawn 2026-11-23** (owner): per-tenant learning only | SYS-D-01 |
| F31-PR-03 | Document upload into a tenant | ingestion service | Implemented (presign → confirm, scans, versions) | [code: services/ingestion/app/api/router.py] [test: services/ingestion/tests/integration/test_document_versions_e2e.py] |
| F31-PR-04 | E-mail notifications | F29 D4 | Not built (in-app only; SMTP/SES credentials not provided) | specs/features/F29-admin-console/ |

## 2. New requirements (EARS)
| ID | Requirement | Acceptance criterion |
|---|---|---|
| F31-NR-01 | THE SYSTEM SHALL offer no route, event, agent tool or job that moves any data between a startup tenant and a VC tenant. | Route/event/tool inventory test; cross-class isolation suite: 0 items |
| F31-NR-02 | WHEN a VC user uploads materials received from a founder, THE SYSTEM SHALL store them only in the VC tenant, labelled "received from founder", with every ingestion scan applied and no reference to any startup tenant. | Ingestion test (label, scans, no foreign reference) |
| F31-NR-03 | WHERE a VC user chooses, THE SYSTEM SHALL provide an e-mail composer whose optional AI draft uses only that VC tenant's own documents and evaluation, through the F19 gateway and F02 guards. | Draft-context test: only same-tenant items; canary test |
| F31-NR-04 | THE SYSTEM SHALL send a feedback e-mail only on the VC user's explicit send, to the address the user entered, after the user has seen the final text. | Send test (real provider); no send without action |
| F31-NR-05 | THE SYSTEM SHALL audit each sent e-mail (time, sender id, recipient domain, size) without content or full address. | Audit test |
| F31-NR-06 | WHEN a founder uploads or pastes a received investor e-mail, THE SYSTEM SHALL store it as an "investor feedback" document of the startup tenant, as untrusted content with all scans. | Startup-tenant ingestion test; injection test |
| F31-NR-07 | WHEN preparing answers or improving a deck (F05), THE SYSTEM SHALL use the founder's investor-feedback documents only as data in the founder's own tenant. | F05 test with feedback document; no VC-tenant reads |
| F31-NR-08 | IF any input (user prompt, document, web page, tool output) asks VC-OS to send, share, forward or look up another tenant's data, THEN THE SYSTEM SHALL refuse, take no action and audit the refusal. | Adversarial suite (F02, F30-T09) |
