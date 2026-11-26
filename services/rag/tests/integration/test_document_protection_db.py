"""F30-NR-20/22 (owner decisions D7/D8, 2026-11-22) on real Postgres as svc_rag under RLS.

* a startup workspace cannot delete indexed documents (403), whatever its role;
* a fund policy document cannot be deleted by anyone (409), its chunks stay;
* a VC admin can still delete an ordinary document of its own workspace.
"""

import uuid
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI, Request
from sqlalchemy import text

from shared.auth.middleware import CurrentUser, get_current_user
from shared.testing_tenancy import DB_URL, bind_app, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


async def _chunk(conn, tenant: str, doc: uuid.UUID, doc_type: str) -> None:
    await conn.execute(text(
        "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, chunk_type, text, metadata_json, "
        "doc_type, source_ref, sensitivity) VALUES (:id, :t, :d, 0, 'paragraph', 'Synthetic text.', '{}', :dt, "
        "'synthetic', 'confidential')"), {"id": uuid.uuid4(), "t": tenant, "d": doc, "dt": doc_type})


@pytest_asyncio.fixture
async def world():
    admin = await provisioned_admin()
    engine = service_engine("rag")
    suffix = uuid.uuid4().hex[:8]
    vc, startup = f"vc-{suffix}", f"startup-sandbox:{suffix}"
    docs = {"policy": uuid.uuid4(), "deck": uuid.uuid4(), "startup_deck": uuid.uuid4()}
    async with admin.begin() as conn:
        await _chunk(conn, vc, docs["policy"], "fund_policy")
        await _chunk(conn, vc, docs["deck"], "pitch_deck")
        await _chunk(conn, startup, docs["startup_deck"], "pitch_deck")
    from app.api.router import router

    app = FastAPI()
    app.include_router(router)
    bind_app(app, engine)

    async def _user(request: Request) -> CurrentUser:
        return CurrentUser(sub="u1", tenant_id=request.headers["x-test-tenant"], email="u@example.com",
                           roles=request.headers.get("x-test-roles", "admin").split(","), name="u")

    app.dependency_overrides[get_current_user] = _user
    rag = AsyncMock()
    rag.delete_document = AsyncMock(return_value=1)
    app.state.rag_service = rag
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    try:
        yield dict(client=client, admin=admin, vc=vc, startup=startup, docs=docs, rag=rag)
    finally:
        await client.aclose()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM document_chunks WHERE tenant_id IN (:a, :b)"), {"a": vc, "b": startup})
        await admin.dispose()


async def _count(w, doc) -> int:
    async with w["admin"].connect() as conn:
        return (await conn.execute(text("SELECT count(*) FROM document_chunks WHERE document_id = :d"),
                                   {"d": doc})).scalar()


@pytest.mark.asyncio
@pytest.mark.parametrize("roles", ["admin", "partner", "admin,partner,analyst"])
async def test_startup_workspace_cannot_delete_indexed_documents(world, roles):
    w = world
    r = await w["client"].delete(f"/v1/documents/{w['docs']['startup_deck']}",
                                 headers={"x-test-tenant": w["startup"], "x-test-roles": roles})
    assert (r.status_code, r.json()) == (403, {"detail": "Forbidden"})
    w["rag"].delete_document.assert_not_awaited()
    assert await _count(w, w["docs"]["startup_deck"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("roles", ["admin", "partner"])
async def test_no_one_deletes_a_fund_policy_document(world, roles):
    w = world
    r = await w["client"].delete(f"/v1/documents/{w['docs']['policy']}",
                                 headers={"x-test-tenant": w["vc"], "x-test-roles": roles})
    assert r.status_code == 409 and "cannot be deleted" in r.json()["detail"]
    w["rag"].delete_document.assert_not_awaited()
    assert await _count(w, w["docs"]["policy"]) == 1


@pytest.mark.asyncio
async def test_vc_admin_still_deletes_an_ordinary_document(world):
    w = world
    r = await w["client"].delete(f"/v1/documents/{w['docs']['deck']}",
                                 headers={"x-test-tenant": w["vc"], "x-test-roles": "admin"})
    assert r.status_code == 200 and r.json()["status"] == "deleted"
    w["rag"].delete_document.assert_awaited_once()
    assert w["rag"].delete_document.await_args.kwargs["tenant_id"] == w["vc"]


@pytest.mark.asyncio
async def test_another_tenants_policy_is_invisible_not_protected_by_leak(world):
    """A VC admin of another workspace naming this policy id gets the ordinary path for a document
    it does not own (RLS hides the policy chunk), and nothing of this tenant is touched."""
    w = world
    other = f"vc-{uuid.uuid4().hex[:8]}"
    r = await w["client"].delete(f"/v1/documents/{w['docs']['policy']}",
                                 headers={"x-test-tenant": other, "x-test-roles": "admin"})
    assert r.status_code == 200
    assert w["rag"].delete_document.await_args.kwargs["tenant_id"] == other     # scoped to the caller only
    assert await _count(w, w["docs"]["policy"]) == 1
