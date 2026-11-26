# F07 Memo Approval and Export — Tasks

**Status:** v0.3 (2026-11-22). Status words (CLAUDE.md): Implemented = code + passing test/recorded run; Partial = documented gap.

Test runs (2026-11-22, test image `vcos-test-runner:local`, real Postgres `vcos-migtest` as service roles under RLS, real Kafka 59092; no paid API called):
- `run_tests_docker.ps1 -Suite services/memo` → **58 passed**, 6 skipped (live-test markers; run in the strict full run)
- `run_tests_docker.ps1 -Suite services/approval` (VCOS_LIVE_TESTS=1, Kafka) → **29 passed**
- `run_tests_docker.ps1 -Suite services/iam` → 66 passed (27 skipped need the e2e stack variables)
- promtool `test rules` → SUCCESS; `check rules` → 22 rules
- `tools/observability/verify_gateway_alerts.ps1` → **7/7 alerts firing in a real Prometheus**, incl. `VcosMemoExportFailing` (real ReportLab font error) and `VcosMemoDecisionsIgnored` (real consumer, version mismatch) → `evals/observability/gateway-alerts-2026-11-22.json`
- full strict backend regression (`run_tests_docker.ps1 -Strict`, live local stores, paid APIs paused) → **1022 passed, 0 failed, 0 error, 0 skipped, 27 paused**. The first run had 19 errors: the catalog-driven table seeders wrote random text into `memos.status`, which the new check constraint refuses. Fixed with `CHECKED_COLUMN_VALUES` plus a drift test. It also had 1 RAG failure that did not reproduce (RAG alone 100 passed; rerun clean).
- `tools/ci/compose_smoke.py` on the full Docker Compose stack → **SMOKE PASSED** incl. F07: submit → `publish_memo` item created from Kafka → analyst 403 → partner approves → memo `approved` from the Kafka decision → PDF export (DejaVu font in the memo image)

| ID | Task | Requirements | Status | Evidence |
|---|---|---|---|---|
| F07-T01 | Verify memo router and approval queue contracts | PR-01–03 | Implemented | design.md §1 |
| F07-T02 | Status/version fields + migration + state machine + immutability + new draft | NR-01, NR-06 | Implemented | migration `7d4b2e9a6c15` (check constraint); `app/core/approval_state.py`; `tests/unit/test_approval_state.py`; `test_memo_approval_db.py::test_tc_gap_d2_02_and_05…` (409 on edit, new draft v2, approved v1 exportable) |
| F07-T03 | Submit → `vc.approval.requested` → system-only `publish_memo` item + reviewer notification | NR-02, NR-09 | Implemented | `POST /v1/memos/{id}/submit`; `approval_request_consumer.py`; `SYSTEM_ONLY_ACTIONS`; tests `test_tc_gap_d2_01…`, `test_submit_fails_closed…` (503, still draft), `test_memo_approval_flow_db.py` (one item per version, users get 403 creating one), compose smoke |
| F07-T04 | Decision via the approval queue (role, version, reason, submitter notified) | NR-03–05, NR-10, NR-11 | Implemented | `approval_decided_consumer.py`; `ApprovalDecidedEvent.entity_version/comment`; IAM kinds `memo_approved`/`memo_returned` with UUID-only link; tests TC-GAP-D2-02…04, `test_nr_10…`, `test_memo_notification_kinds.py`, approval flow test (analyst 403, event carries version + comment on real Kafka) |
| F07-T05 | Markdown + PDF export, citations, footer, tenant check | NR-07, NR-08 | Implemented | `app/core/export.py` (ReportLab, HTML escaped); `GET /v1/memos/{id}/export?format=md|pdf|json&version=n`; `tests/unit/test_export.py` (PDF parsed with pypdf, footer on every page), `test_nr_08…` (other tenant 404 on read/export/versions), compose smoke PDF |
| F07-T06 | Frontend: memo approval panel, exports, queue link, notification kinds | — | Implemented | `components/memos/memo-approval-panel.tsx` (8 Vitest tests; Vitest total 44 passed); `tools/ci/ui_e2e.ps1` → **UI VERIFICATION PASSED, Playwright 21 passed** incl. `e2e/memo-approval.spec.ts`: analyst submits → partner returns it with a reason in the queue → reason shown + author notification links to the memo → resubmit → partner approves → locked, Markdown/PDF downloads with status, citation and footer → new draft v2, approved v1 still exportable; other workspace gets "Not found" |
| F07-T07 | Metrics, alerts, Grafana panels | NR-12 | Implemented | 4 metrics (series pre-created at 0 — without that the first failure never alerted, found by the real-Prometheus run); 2 alerts + promtool tests; Grafana panels 16–17; real-Prometheus record above |

**Known limits (documented, not hidden):** the PDF font (DejaVu Sans) has no CJK glyphs, so Chinese/Japanese/Korean text renders as empty boxes; DOCX export is not offered (owner decision open); memo *generation* still needs the one paid run before deployment (paused, CLAUDE.md).

**Fix 2026-11-26 (stale approval card):** the approval queue's decision routes now commit BEFORE the response is sent (`services/approval/app/api/queue.py` `_commit_before_response`). The tenant-session dependency commits in its teardown, which FastAPI 0.165 runs after the response; the partner's page re-read the queue immediately and could still see the decided item as pending (Playwright `memo-approval.spec.ts` failed intermittently with "Approve memo: … still visible" while the server logged the decision as saved). Other write routes rely on the same teardown commit; a shared fix (dependency `scope="function"` or explicit commits) is tracked as a follow-up.
