# Feature spec template — split into the seven files below

Replace `F<nn>` / `<Name>`. Every current-state statement needs an evidence tag (`specs/README.md` §2). Delete guidance lines in italics.

---
## FILE: scope.md
# F<nn> <Name> — Scope
**Status:** Draft v0.1 (<date>) · **Gate:** G0 not yet approved · **Phase:** <P#>
## Problem
*What is wrong or missing today, with evidence tags.*
## In scope
1. …
## Out of scope
| Item | Reason |
## Tenant boundary
*Which data classes (C1–C4) this feature touches and who may see them.*
## Acceptance gate (G5)
*Which requirement criteria and suites must pass.*

---
## FILE: requirements.md
# F<nn> <Name> — Requirements
## 1. Previous requirements
| ID | Previous requirement | Source | As-built status | Evidence |
*F<nn>-PR-nn — earlier promises (docs, slides, prior specs) and what the code actually does.*
## 2. New requirements
| ID | Requirement (EARS) | Acceptance criterion |
*F<nn>-NR-nn — include tenancy, PII/PHI and prompt-injection requirements when the feature touches tenant data or an LLM.*
## 3. Open items
*`[DECISION NEEDED]` and `[UNVERIFIED]` items.*

---
## FILE: design.md
# F<nn> <Name> — Design
## 1. Components | ## 2. Data flow | ## 3. Data model | ## 4. Threat model (tenancy, PII/PHI, injection) | ## 5. Test design | ## 6. Traceability (requirement → component → task)

---
## FILE: plan.md
# F<nn> <Name> — Plan
| Step | Content | Tasks | Exit check |
**Dependencies:** … **Rollback:** …

---
## FILE: rules.md
# F<nn> <Name> — Feature Rules
*Additions to `specs/system/rules.md` only; never relaxations. IDs F<nn>-R-nn.*

---
## FILE: skill.md
# F<nn> <Name> — Skills and Evaluation
## Agents | ## Knowledge required | ## Evaluation suite (suite, metric, target)

---
## FILE: tasks.md
# F<nn> <Name> — Tasks
| ID | Task | Requirements | Tests / proof | Agent | Depends |
*First task verifies every [UNVERIFIED] item. Each task ≤ 1 day. EVAL records are appended under each task as it completes.*
