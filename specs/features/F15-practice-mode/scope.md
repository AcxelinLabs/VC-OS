# F15 Practice-Mode Q&A Simulator — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P4

## Problem
"An AI VC roleplays your first meeting. Asks the hardest questions partners actually ask. Scores your answers" is marked partially implemented; the dedicated workflow and UI are missing [doc: docs/CUSTOMER_PRESENTATION.md Slide 8 #7, Slide 12]. It is a Pro-plan feature (Slide 14).

## In scope
A conversational practice-interviewer agent (F20) for startup persona, Pro plan only (F19/F06); questions grounded in the founder's own deck plus generic question categories; per-answer feedback and a session score with explanation; transcripts stored in the startup sandbox with retention and delete; guardrails.

## Out of scope
Voice/video; impersonating real investors or firms; predicting real funding outcomes.

## Acceptance gate (G5)
Persona/plan denial tests; grounding tests; injection tests on founder answers; transcript isolation and deletion tests.
