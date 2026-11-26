"""Upload gate: has this founder accepted the current terms and data notice? (specs F04-NR-07)

IAM owns and writes ``consent_records``; ingestion only reads them, through the declared grant
``CROSS_SERVICE_READS["ingestion"]`` (``shared/db/roles.py``) in its tenant-bound session, so RLS limits
the read to the caller's own workspace. The current versions are in ``shared/tenancy/consent.py``.
"""

from __future__ import annotations

from sqlalchemy import text

from shared.tenancy.consent import CONSENT_DOCUMENTS


async def has_current_consent(db, tenant_id: str, user_sub: str) -> bool:
    rows = (await db.execute(text(
        "SELECT document, version FROM consent_records WHERE tenant_id = :t AND user_id = :u"),
        {"t": tenant_id, "u": user_sub})).all()
    accepted = {(r.document, r.version) for r in rows}
    return all((doc, ver) in accepted for doc, ver in CONSENT_DOCUMENTS.items())
