# F06 Quota and Billing Hook — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F06-PR-01 | 3 free deck analyses/month, then paywall | [doc: docs/AWS_DEPLOYMENT.md §7] | Not implemented | [doc: docs/GAP_ANALYSIS.md §B5] |
| F06-PR-02 | Plans Free / Pro $49 / Launch $199 with listed features | [doc: docs/CUSTOMER_PRESENTATION.md Slide 14] | Not implemented | §B5 |
| F06-PR-03 | Stripe vs AWS Marketplace for billing | AWS_DEPLOYMENT §16 | Open decision | — |
| F06-PR-04 | Approval service metered endpoints | Slide 12 | `[UNVERIFIED]` | F06-T01 |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F06-NR-01 | THE SYSTEM SHALL store each startup tenant's plan and entitlements (feature flags, monthly limits) server-side. | Entitlement model tests |
| F06-NR-02 | WHEN a quota-counted action is requested, THE SYSTEM SHALL atomically check and reserve one unit before starting work, and release it if the work fails before producing output. | Concurrency test: 10 parallel requests at 2 remaining → exactly 2 succeed |
| F06-NR-03 | IF the quota is exhausted, THEN THE SYSTEM SHALL refuse with HTTP 402 and a reason code, without calling a model. | Test |
| F06-NR-04 | THE SYSTEM SHALL provide the plan tier to F19 so plan-restricted tasks (e.g. practice mode) are denied on Free. | Routing test |
| F06-NR-05 | WHEN a billing webhook arrives, THE SYSTEM SHALL verify its signature, process it idempotently, and update entitlements with an audit record. | Signature + replay tests |
| F06-NR-06 | THE SYSTEM SHALL never receive or store card numbers; payment SHALL use the provider's hosted checkout. | Code/schema review |
| F06-NR-07 | THE SYSTEM SHALL count quota over a rolling 30-day window (owner decision 2026-11-26; supersedes "UTC calendar months"). One generated F05 feedback memo counts as one review; uploads do not count. | Boundary tests (a review exactly 30 days old no longer counts) |
| F06-NR-08 | Client-supplied headers or parameters SHALL NOT affect quota decisions. | TC-SEC-10 |
