# F23 Investor Outreach Assistant — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F23-PR-01 | Investor CRM lite for founders ("who am I pitching, when, status") | [doc: docs/CUSTOMER_PRESENTATION.md Slide 12] (1 week, LOW) | Not built | — |
| F23-PR-02 | Competitor parity: matching + outreach drafting | [claimed: https://www.evalyze.ai/] | Not built in VC-OS | [doc: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §4] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F23-NR-01 | WHEN a founder selects an investor, THE SYSTEM SHALL draft an outreach message using only the founder's own deck/memo and the investor's published profile. | Context-source test |
| F23-NR-02 | THE SYSTEM SHALL NOT send messages; the founder copies or exports the draft to their own email client. | No send capability in code (review + test) |
| F23-NR-03 | Drafts SHALL NOT claim facts absent from the founder's materials (traction, customers, raised amounts). | Grounding test |
| F23-NR-04 | THE SYSTEM SHALL keep an outreach tracker per startup sandbox (investor, date, status, notes) visible only to that sandbox. | Isolation test |
| F23-NR-05 | Investor data SHALL come only from F14 opt-in profiles or F16 licensed reference data, with source shown. | Source test |
| F23-NR-06 | Drafting SHALL be plan-gated and quota-counted via F19/F06. | Plan + quota tests |
