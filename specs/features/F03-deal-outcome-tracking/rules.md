# F03 Deal-Outcome Tracking — Feature Rules

Adds to `specs/system/rules.md`.

- **F03-R-01** No cross-tenant reads in any outcome, correlation or history query — including "anonymous" aggregates — ever (Blocker; SYS-D-01 resolved 2026-11-23: per-tenant only).
- **F03-R-02** Statistics are never reported without sample size, method and confidence interval; below the minimum sample, report "insufficient data".
- **F03-R-03** Outcome records are never updated or deleted by service code; corrections are new rows.
- **F03-R-04** Model or rubric weights are never changed automatically from outcome data.
- **F03-R-05** Marketing or UI copy may not describe correlations as predictions of returns unless a validated backtest exists (evidence required at G6).
