---
inclusion: always
---

# Structure steering — VC-OS

Canonical content: #[[file:specs/steering/structure.md]]

Essentials:
- `services/<name>/app/{api,core,models,schemas,consumers}`, tests in `services/<name>/tests/{unit,integration}`.
- Cross-cutting chokepoints live in `shared/` (auth, db, events, llm, utils) — never copied per service.
- Specs: `specs/system/` (platform) and `specs/features/F<nn>-<name>/` (scope, requirements, design, plan, rules, skill, tasks). Registry: `specs/features/_registry.md`.
- Docs: `docs/` (analysis, architecture, deployment, testing, slides).
