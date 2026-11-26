# F04 Startup Identity and Frontend — Plan

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G3 not yet approved

| Step | Content | Tasks | Exit |
|---|---|---|---|
| 0 | Identity option, app layout, upload limits, bot protection decided | human | recorded |
| 1 | Identity + tokens + persona guard | T01–T03 | claim + 403 tests |
| 2 | Routing context, build check, consent | T04–T06 | tests |
| 3 | Deletion, limits | T07, T08 | tests |
| 4 | Startup UI + E2E | T09, T10 | TC-E2E-02 |

**Dependencies:** F01 (sandbox rules), F02 (upload content), F19 (routing context). F05/F06/F15 add pages later.
**Rollback:** startup sign-up behind a flag; disabling it does not affect VC tenants.
