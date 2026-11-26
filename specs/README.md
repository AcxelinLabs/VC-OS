# VC-OS — Scope-Driven Development (SDD)

**Status:** Draft v0.1 · **Created:** 2026-11-14 · **Owner/approver:** Product owner (TBD — every gate below needs a named human approver before work proceeds)

This folder is the single source of truth for *what* VC-OS must do, *why*, *how*, and *in what order* — for the platform as a whole and for each feature. Code changes are only made against an approved spec; every step is evaluated before the next one starts.

## 1. Layout

```
specs/
├── README.md                ← this file: process, evidence notation, gates
├── steering/                ← always-loaded context for every agent and human
│   ├── product.md           what VC-OS is, who it serves, principles
│   ├── tech.md              verified stack (as built) vs. target (planned)
│   ├── structure.md         repo map, naming, where things go
│   └── guardrails.md        non-negotiables: evidence, tenancy, PII/PHI, prompt injection
├── system/                  ← platform-wide spec set
│   ├── scope.md  requirements.md  design.md  plan.md  rules.md  skill.md  tasks.md
└── features/
    ├── _registry.md         every feature, priority, spec status, dependencies
    └── F<nn>-<name>/        one folder per feature, same 7 files as system/
        ├── scope.md         in / out of scope, tenant boundary, acceptance gate
        ├── requirements.md  PREVIOUS requirements (with as-built status) + NEW requirements (EARS)
        ├── design.md        components, data, threat model, traceability
        ├── plan.md          phases, dependencies, gates, rollback
        ├── rules.md         feature-specific rules on top of system/rules.md
        ├── skill.md         agents, knowledge and evaluation suite this feature needs
        └── tasks.md         atomic tasks → requirement IDs → tests → eval evidence
```

Executable harness (Claude Code): `.claude/agents/vcos-*.md` (the multi-agent team) and `.claude/skills/vcos-sdd/` (the workflow + template). See `system/skill.md`.

## 2. Evidence notation (no-hallucination rule)

Every statement about the **current** system must carry one of these tags. A statement without a tag is treated as unverified and fails the evidence gate.

| Tag | Meaning | Example |
|---|---|---|
| `[code: path:line]` | Read directly in source | `[code: shared/db/session.py:26-34]` |
| `[doc: path §x]` | Stated in a project document | `[doc: docs/GAP_ANALYSIS.md §A11]` |
| `[test: path → result]` | Observed test output | `[test: services/portfolio/tests/unit → 13/13 passed]` |
| `[UNVERIFIED]` | Not checked yet — a task must verify it before design depends on it | |
| `[DECISION NEEDED]` | Requirement conflict or policy choice for a human owner | |
| `[claimed]` | Marketing / vendor claim, not verified in code | |

Requirement IDs: `SYS-PR-nn` / `SYS-NR-nn` (system previous / new), `Fnn-PR-nn` / `Fnn-NR-nn` (feature). Task IDs: `SYS-Tnn`, `Fnn-Tnn`.

## 3. Gate flow (evaluation at every step)

```
G0 Scope ─► G1 Requirements ─► G2 Design ─► G3 Plan+Tasks ─► G4 Per-action (each task) ─► G5 Verification ─► G6 Release truth
```

Each gate has an owner agent, an evaluator agent, and pass criteria defined in `system/rules.md` §3. A gate is passed only when its evaluation record (format in `system/skill.md` §4) is written into the spec file and a human approver signs it. **No gate may be skipped; a failed gate sends work back one step.**

## 4. Current spec coverage

| Spec | Status |
|---|---|
| steering/* | Draft v0.1 |
| system/* | Draft v0.1 — G0–G3 not yet approved |
| F01–F26 (all 26 features) | Draft — every feature has its 7 files; **no gate approved yet; no feature in this table is implemented by virtue of having a spec** (rule R-EV-05) |
