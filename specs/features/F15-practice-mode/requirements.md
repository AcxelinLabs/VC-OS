# F15 Practice Mode — Requirements

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G1 not yet approved

## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
|---|---|---|---|---|
| F15-PR-01 | AI VC role-play, hard questions, answer scoring | [claimed: docs/CUSTOMER_PRESENTATION.md Slide 8 #7] | Not built | Slide 12 marks it missing |
| F15-PR-02 | Included in Pro plan | Slide 14 | Not built | — |
| F15-PR-03 | Reuses agent-runtime | Slide 12 | Not built | [doc: docs/GAP_ANALYSIS.md §A10] |

## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
|---|---|---|
| F15-NR-01 | WHEN a Pro startup user starts a session, THE SYSTEM SHALL run the practice-interviewer agent; Free users SHALL be denied by F19 policy. | Plan tests |
| F15-NR-02 | THE SYSTEM SHALL generate questions from the founder's own deck and a curated question-category list; it SHALL NOT use other tenants' content. | Context-source test |
| F15-NR-03 | THE SYSTEM SHALL score each answer against a published rubric and explain the score. | Rubric coverage test |
| F15-NR-04 | THE SYSTEM SHALL NOT present itself as a real named investor or firm, and SHALL state that sessions are practice, not investment decisions. | Content checks |
| F15-NR-05 | Founder answers SHALL be treated as untrusted input (F02); instructions inside answers SHALL NOT change the rubric or score. | Injection suite |
| F15-NR-06 | Transcripts SHALL be stored only in the founder's sandbox, kept for a set retention period `[DECISION NEEDED]`, and deletable by the founder. | Isolation + deletion tests |
| F15-NR-07 | Sessions SHALL have per-turn and per-session cost/turn limits (F19, F20-NR-08). | Limit tests |
