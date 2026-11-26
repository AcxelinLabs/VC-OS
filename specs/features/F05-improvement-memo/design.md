# F05 Improvement-Memo Mode — Design

**Status:** v0.2 (2026-11-23) · supersedes Draft v0.1. Owner order 2026-11-23: F05 → F06 → F30 → F31. F05-T01 (code read, 2026-11-23): memo templates are a static dict in `services/memo/app/core/template_manager.py`; sections are written by `section_writer.py` through the AI guard (`TaskType.MEMO_DRAFT` / `IC_MEMO`); generation gathers RAG (required) + screening/financial/market (optional) with the caller's token (`memo_orchestrator.py`); the routing policy has **no ALLOW rule for startup workspaces** and denies them `memo_draft`, `scoring` and the other VC tasks (`config/llm/routing-policy.yaml` rule `startup-vc-only-tasks`).

## 1. Flow
```
Founder (startup admin) ── /startup/feedback ── "Get improvement feedback"
  └► memo service POST /v1/improvement-memos (startup workspaces only; VC firms 403)
       context: RAG /v1/retrieve with the CALLER's token → only the founder's own documents (RLS + tenant filter)
                no screening / financial / market / VC data (F05-R-02, principle 6)
       sections: strengths, weaknesses, slide_suggestions, comparables, next_steps
       └► model sections through the guard, task `improvement_memo` (F19; persona startup)
       └► slide_suggestions: model returns JSON items {source: n, suggestion}; an item whose source is not one
          of the founder's chunks WITH a page/slide number is dropped (F05-NR-02); kept items show "Slide/page p"
       └► comparables: fixed text, no model call — reference data (F16) is not built, so no names can appear (NR-03)
       └► disclaimer: fixed text added by code to every memo (NR-05)
       └► grounding (F02-T09) as for VC memos: uncited factual sentences labelled [unsupported]
  stored in the founder's own tenant (memos table, kind `improvement`), versioned; export Markdown/PDF (F07)
  never submitted for VC approval (submit refused for startup workspaces)
```

## 2. Components
| Component | Design |
|---|---|
| Template | `improvement` in `template_manager.py`: strengths, weaknesses, slide_suggestions, comparables, next_steps. Prompts in code (F21 registry not built). |
| Memo kind | `memos.kind` (`investment` default \| `improvement`), migration; improvement memos only in startup workspaces (check in code + test). |
| Routing | task type `improvement_memo`: classes `[api-mid, local-small]`, quality floor 0.80; rule `startup-improvement-memo` ALLOW for `tenant_class: startup`, `roles_any: [admin]`. C3 decks → self-hosted only; a model measured below the floor is never chosen → refused with a clear message (no quality trade-off, R-LLM-05). Measurement: `tools/eval/model_quality.py` suite `improvement_memo` (local models now; API models = paid, run before deployment). |
| Scorecard | Not used: scoring is a VC task denied to startup workspaces by policy. NR-01 amended (deck only). |
| Comparables | Fixed "not available yet" text until F16 exists; when F16 lands, only reference rows with source and date. |
| Quota | F06 (next): each generated memo counts; until then, F05-T07 stays Partial. |
| API | `POST /v1/improvement-memos` (generate), `GET /v1/improvement-memos` (list), `GET /v1/memos/{id}` and export reuse F07 routes; `POST /v1/memos/{id}/submit` refuses startup workspaces (409). |
| UI | `/startup/feedback`: generate button (admin), list, memo view with page references, disclaimer, export; loading / empty / error / refused (personal data, no model) states. |
| Observability | `vcos_improvement_memos_total{outcome}` (generated, refused_policy, no_evidence, failed), `vcos_improvement_suggestions_dropped_total`; guard/gateway metrics as for all model calls. |

**Threats:** invented comparables (fixed text, no model call); injection from the deck (guard: data blocks, F02 detectors, review flag); VC data in context (only the caller's own RAG, no other service is called — test); overstated advice (system prompt + disclaimer; F05-R-03).

**Traceability:** NR-01 → T02 (context test) · NR-02 → T03 · NR-03 → T04 · NR-04 → T05 · NR-05 → T02 · NR-06 → T06 · NR-07 → T07 (F06) · UI → T08
