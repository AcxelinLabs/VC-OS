"""F30-NR-21: the startup-document lock triggers are installed, enabled, keyed on the real sandbox
prefix, and every locked column exists (a renamed column would silently stop being protected)."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from shared.auth.jwt_policy import SANDBOX_PREFIX
from shared.db.document_protection import (
    DOCUMENT_CHUNKS_LOCKED,
    RAW_DOCUMENTS_FILL_ONCE,
    RAW_DOCUMENTS_LOCKED,
    trigger_sql,
)

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

TABLES = {"raw_documents": RAW_DOCUMENTS_LOCKED + RAW_DOCUMENTS_FILL_ONCE, "document_chunks": DOCUMENT_CHUNKS_LOCKED}


def test_trigger_sql_uses_the_sandbox_prefix_and_allows_only_the_eraser():
    sql = "\n".join(trigger_sql("raw_documents", RAW_DOCUMENTS_LOCKED, RAW_DOCUMENTS_FILL_ONCE))
    assert f"LIKE '{SANDBOX_PREFIX}%'" in sql
    assert "current_user = 'vcos_eraser'" in sql and "rolsuper" in sql
    assert "BEFORE UPDATE OR DELETE ON raw_documents" in sql


@pytest.mark.asyncio
async def test_triggers_are_installed_and_every_locked_column_exists():
    engine = create_async_engine(DB_URL, hide_parameters=True)
    try:
        async with engine.connect() as conn:
            for table, columns in TABLES.items():
                existing = set((await conn.execute(text(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' "
                    "AND table_name = :t"), {"t": table})).scalars())
                assert set(columns) <= existing, (table, set(columns) - existing)
                state = (await conn.execute(text(
                    "SELECT tgenabled::text FROM pg_trigger WHERE tgname = :n AND tgrelid = CAST(:t AS regclass)"),
                    {"n": f"trg_vcos_protect_startup_{table}", "t": table})).scalar()
                assert state == "O", (table, state)                     # 'O' = enabled (origin)
    finally:
        await engine.dispose()
