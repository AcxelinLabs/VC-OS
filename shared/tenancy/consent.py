"""Founder consent (specs F04-NR-07): the current versions of the documents founders accept.

IAM records acceptance in ``consent_records`` (onboarding, /v1/startup/consent); the ingestion upload
gate (``services/ingestion/app/core/consent.py``) checks it before a startup upload. A new version here
requires every founder to accept again before the next upload.
"""

from __future__ import annotations

TERMS_VERSION = "2026-11-23"           # approved by the owner 2026-11-23
DATA_NOTICE_VERSION = "2026-11-23.2"   # .2: every upload is virus-scanned (owner decision 2026-11-23)
CONSENT_DOCUMENTS: dict[str, str] = {"terms": TERMS_VERSION, "data_processing": DATA_NOTICE_VERSION}
