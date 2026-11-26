# VC-OS — Spec-Driven Development (Kiro-style)

**Date:** 2026-11-15 · **Status of this method:** documented and set up as files; no feature has yet passed a gate, and no feature listed here is implemented because it has a spec (rule R-EV-05).

## 1. Why
Earlier VC-OS documents marked capabilities "✅ Implemented" that the code did not have (`docs/GAP_ANALYSIS.md` §D). Spec-driven development makes the spec the contract, requires evidence for every status claim, and evaluates every step before the next one — for human developers, Claude Code, Kiro, and VC-OS's own AI agents.

## 2. Layout

```
.kiro/                         ← entry points for Kiro (AWS's spec-driven IDE)
├── steering/                  ← steering files with Kiro `inclusion` front matter
│   ├── product.md  tech.md  structure.md        (inclusion: always)
│   ├── guardrails.md  spec-workflow.md          (inclusion: always)
│   ├── tenancy-data-layer.md                    (inclusion: fileMatch — data-layer files)
│   └── llm-and-agents.md                        (inclusion: fileMatch — model/agent files)
└── specs/
    ├── README.md              ← maps Kiro's requirements/design/tasks to specs/features/*
    └── system/, F01…F26/      ← GENERATED requirements.md, design.md, tasks.md (Kiro checkboxes)
                                  by tools/sdd/gen_kiro_specs.py — never edit by hand

specs/                         ← canonical spec content (single source of truth)
├── README.md                  evidence tags, gates, coverage
├── steering/                  product, tech, structure, guardrails
├── system/                    scope, requirements, design, plan, rules, skill, tasks
└── features/_registry.md + F01…F26/ (7 files each)

CLAUDE.md                      ← loaded by every Claude Code session (truthfulness rules)
.claude/agents/vcos-*.md       ← 7 development agents (Claude Code)
.claude/skills/vcos-sdd/       ← workflow skill + feature template (Claude Code)
```

The `.kiro/steering/*.md` files use `#[[file:…]]` references to pull in the canonical files and also restate the essentials, so they still work if references are not resolved. **Verify the front-matter keys (`inclusion`, `fileMatchPattern`) and the `#[[file:…]]` syntax against the Kiro version you use** `[UNVERIFIED in this environment — Kiro was not available to test]`.

## 3. Mapping to Kiro concepts

| Kiro concept | VC-OS equivalent | Notes |
|---|---|---|
| Steering (`.kiro/steering/*.md`) | `.kiro/steering/*` → `specs/steering/*` | `always` for product/tech/structure/guardrails/workflow; `fileMatch` for tenancy and LLM rules |
| Spec `requirements.md` (user stories + EARS acceptance criteria) | `specs/features/F*/requirements.md` | adds a **previous requirements** table with as-built status and evidence |
| Spec `design.md` | `specs/features/F*/design.md` | always includes threat model (tenancy, PII/PHI, injection) and traceability |
| Spec `tasks.md` (task list linked to requirements) | `specs/features/F*/tasks.md` | tables with requirement IDs, tests, agent, dependencies; EVAL record per task |
| — | `scope.md`, `plan.md`, `rules.md`, `skill.md` | VC-OS additions: explicit scope/tenant boundary, phase plan, feature rules, agent + evaluation suite |
| Agent hooks | Claude Code hooks — proposed, not installed (`specs/system/tasks.md` SYS-T12) | needs owner approval because it changes harness config |
| Spec phases (requirements → design → tasks → execute) | gates G0 scope → G1 requirements → G2 design → G3 plan/tasks → G4 per task → G5 verify → G6 truth | `specs/system/rules.md` §3 |

## 4. The workflow

| Gate | Produces | Owner agent | Evaluated by | Pass when |
|---|---|---|---|---|
| G0 Scope | `scope.md` | vcos-scope-steward | vcos-tenancy-guard | in/out of scope, tenant boundary, data classes, decisions listed |
| G1 Requirements | `requirements.md` | vcos-scope-steward | vcos-evidence-auditor, vcos-tenancy-guard | previous reqs evidenced; new reqs EARS + acceptance criteria |
| G2 Design | `design.md` | vcos-architect | vcos-tenancy-guard, vcos-evidence-auditor | every req traced; threats covered; only as-built assumptions |
| G3 Plan + tasks | `plan.md`, `tasks.md`, `rules.md`, `skill.md` | vcos-planner | vcos-evaluator | tasks ≤ 1 day, mapped to reqs + tests |
| G4 Each task | code + tests | vcos-implementer | vcos-evaluator, vcos-tenancy-guard | named tests pass (raw output), no secrets/PII, tenancy review |
| G5 Verification | test results | vcos-evaluator | human | feature evaluation suite passes; recorded in `docs/testing/TEST_RESULTS.md` |
| G6 Release truth | status doc updates | vcos-evidence-auditor | human | no claim without evidence |

A human approver signs every gate. A failed gate sends work back one step.

## 5. Writing requirements (EARS)

```
WHEN <trigger>, THE SYSTEM SHALL <response>.
IF <unwanted condition>, THEN THE SYSTEM SHALL <response>.
WHERE <feature/option applies>, THE SYSTEM SHALL <response>.
THE SYSTEM SHALL <always-true behaviour>.
```
Every requirement has an ID (`F<nn>-NR-<nn>`) and a testable acceptance criterion. Earlier promises are recorded as `F<nn>-PR-<nn>` with source and real status — **Implemented / Partial / Not built / Unverified** only.

## 6. Evidence tags (no hallucination)
`[code: path:line]` · `[doc: path §x]` · `[test: path → result]` · `[UNVERIFIED]` · `[DECISION NEEDED]` · `[claimed]` (marketing/vendor). Untagged current-state statements fail the evidence gate.

## 7. How to use it
- **Claude Code:** ask "run vcos-sdd for F01" (the skill drives the agents gate by gate), or implement a single task: "implement F01-T03 with vcos-implementer, then evaluate".
- **Kiro:** open the repo; steering in `.kiro/steering/` loads automatically per its front matter; use `.kiro/specs/README.md` to find each feature's spec files.
- **Humans:** read `specs/features/_registry.md`, pick the next feature by phase, approve gates, merge.

## 8. Current state of the spec program (2026-11-15)
- 26 features, each with 7 files; system spec set; steering; 7 agents; 1 skill — all **draft**, no gate approved.
- Open owner decisions: SYS-D-01 (cross-tenant learning), SYS-D-02 (startup-to-VC sharing consent), SYS-D-03 (eval thresholds), plus per-feature `[DECISION NEEDED]` items.
- Nothing in the F01–F26 specs is implemented yet except where a feature's "previous requirements" table says Implemented with evidence.
