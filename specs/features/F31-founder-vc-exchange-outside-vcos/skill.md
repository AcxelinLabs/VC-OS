# F31 Founder ↔ VC Exchange Outside VC-OS — Skills and Evaluation

**Agents:** scope-steward, implementer, evaluator, tenancy-guard (cross-class isolation), evidence-auditor (G6 — Slide 11).
**Knowledge:** product principle 6 (`specs/steering/product.md`); F01 sandbox rules; F02 guards and canaries; SMTP/SES sending; F05 improvement memo.

| Suite | Pass |
|---|---|
| Cross-class isolation (all stores, events, prompts, tools) | 0 cross-tenant items |
| Route / event / agent-tool inventory | no cross-tenant path |
| Injected "share/send/look up" requests | 100% refused and audited |
| AI draft context | same-tenant items only (canary test) |
| E-mail send | only on explicit action; real provider send recorded; audit content-free |
