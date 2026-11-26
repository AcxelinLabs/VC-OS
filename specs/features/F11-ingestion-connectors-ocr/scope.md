# F11 Email/Drive Connectors and Screenshot OCR — Scope

**Status:** Draft v0.1 (2026-11-15) · **Gate:** G0 not yet approved · **Phase:** P3

## Problem
Ingestion parses PDF, DOCX, XLSX, PPTX, HTML/TXT, EML/MSG and CSV, but "connectors" are only database records — no Gmail/IMAP or Google Drive client code — and there is no screenshot/image or OCR support [doc: docs/GAP_ANALYSIS.md §D1]. The ingestion image installs `libmagic1` and `poppler-utils` only [code: services/ingestion/Dockerfile:2-3].

## In scope
Gmail (or IMAP) and Google Drive read-only connectors with per-tenant OAuth tokens; scheduled sync; image/screenshot OCR; hidden-text extraction hook for F02 injection detection; connector failure handling.

## Out of scope
Outlook/OneDrive, Dropbox, CRM imports (future specs); writing back to mailboxes or drives.

## Decisions needed
`[DECISION NEEDED]` OCR engine (local Tesseract vs. a vision model through F19 — the latter sends images to a provider and must pass data-class checks); malware scanning of uploads.

## Acceptance gate (G5)
TC-GAP-D1-01…05 [doc: docs/testing/TEST_CASES.md §2.1].
