# F25 Batch / Cohort Screening — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F25-PR-01 | Configurable rubric, scoring API, ranked pipeline | [doc: docs/CUSTOMER_PRESENTATION.md Slide 4 #4] | Implemented (single startup) | [doc: docs/GAP_ANALYSIS.md §E] |
| F25-PR-02 | 300–500 decks screened per analyst per week | Slide 5 | Unverified projection | — |
| F25-PR-03 | Competitor parity: batch + thesis scoring | [claimed: https://peachdeck.vc/] | Not built in VC-OS | [doc: docs/VC-OS_Feature_Status_and_Competitor_Comparison.md §4] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F25-NR-01 | WHEN an analyst uploads a cohort, THE SYSTEM SHALL create one ingestion + scoring job per deck and report progress. | Batch job test |
| F25-NR-02 | BEFORE running, THE SYSTEM SHALL show an estimated model cost (F19 catalog prices) and require confirmation if above the tenant's threshold. | Estimate test |
| F25-NR-03 | THE SYSTEM SHALL let partners define a thesis profile that sets scorecard weights and hard filters; filter outcomes SHALL be explained per startup. | Thesis tests |
| F25-NR-04 | Batch scores SHALL equal single-run scores for the same deck, template and model version. | Parity test |
| F25-NR-05 | THE SYSTEM SHALL produce a cohort comparison (ranking, dimension distribution) and an export for reviewers. | Report test |
| F25-NR-06 | No startup SHALL be auto-rejected; rankings are advisory. | No status change without human action |
| F25-NR-07 | Each deck in a batch SHALL pass F02 injection detection independently; flagged decks are marked for human review. | Injection fixture in batch |
