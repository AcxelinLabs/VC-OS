# F24 Report Export and Data-Room Pack (founder sends it themselves) — Scope

**Status:** v0.2 (2026-11-23), re-scoped by owner decision · supersedes Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P2 · **Origin:** competitor gap + Slide 12

## Owner decision (2026-11-23)
No deck, data or information of a startup tenant is shared or fed to a VC tenant inside VC-OS. The founder e-mails the materials they choose to a VC user, and the VC user uploads them into the VC workspace (product principle 6, SYS-NR-18/19). v0.1's VC-OS-hosted share links (`/s/{token}`), which VC-OS would serve to whoever opens them, are **withdrawn**. `[CONFIRM]` with the owner whether read-only external links are ever wanted; until then they are out of scope.

## Problem / competitor gap
Pitchera delivers a shareable PDF report [claimed: https://pitchera.ai/]; VC-OS planned a "deal-room export (shareable link)" and a Launch plan with "full data room + memo export" [doc: docs/CUSTOMER_PRESENTATION.md Slide 12, Slide 14]. Memo export now covers Markdown and PDF (F07, 2026-11-22), but founders have no packaged export.

## In scope
- The founder exports selected artifacts of their own startup tenant (feedback report, improvement memo, data-room index, their own deck) as downloadable files (PDF/Markdown; a ZIP pack). Each file is watermarked "Prepared by <startup workspace> on <date>" and carries no hidden metadata.
- The founder attaches the files to their own e-mail outside VC-OS. VC-OS sends nothing.
- VC side: internal PDF export within the firm tenant (F07).

## Out of scope
VC-OS-hosted links or pages served to other parties; sending e-mails for founders; public listing of startups; any import of these files into a VC tenant except a VC user's own manual upload (SYS-NR-19).

## Acceptance gate (G5)
Export scope test (only the founder's selected artifacts of their own tenant), watermark and metadata tests, cross-tenant tests, no public endpoint (route inventory).
