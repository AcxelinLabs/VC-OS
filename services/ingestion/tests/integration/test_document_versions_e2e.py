"""F30-T14 / NR-21 end to end on real stores: the ingestion API as ``svc_ingestion`` (RLS), a real
S3-compatible object store and a real Kafka broker.

* the stored original lives under a key no upload URL points to — re-uploading to the old upload
  URL cannot change it;
* a change is a NEW version (version n + 1, ``previous_version_id``); the old row is untouched;
* only the latest version can be replaced (409), another tenant's document cannot (404), a fund
  policy cannot (409), identical content creates no version;
* the document list shows the latest versions; the history shows every version;
* the database refuses changing or deleting a startup document, even from the service role.

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP, VCOS_TEST_S3_ENDPOINT.
"""

import os
import uuid

import boto3
import httpx
import pytest
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import app.api.router as router_module
import app.core.s3_client as s3_module
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.testing_documents import simple_pdf
from shared.testing_live import require_live
from shared.tenancy.consent import CONSENT_DOCUMENTS
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

BUCKET = "vcos-versions-test"
# startup workspaces may upload only PDF/PPTX/DOCX/XLSX (F04-NR-09): real PDFs
V1 = simple_pdf("Helios Grid pitch deck v1. ARR 1.2M USD, 12 employees, raising a 5M USD seed round.")
V2 = simple_pdf("Helios Grid pitch deck v2. ARR 1.6M USD, 15 employees, raising a 6M USD seed round.")


@pytest.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KAFKA_BOOTSTRAP", "VCOS_TEST_S3_ENDPOINT")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", os.environ.get("VCOS_TEST_S3_KEY", "vcostest"))
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", os.environ.get("VCOS_TEST_S3_SECRET", "vcostest"))
    monkeypatch.setattr(s3_module, "_ENDPOINT_URL", os.environ["VCOS_TEST_S3_ENDPOINT"])
    monkeypatch.setattr(s3_module, "_PUBLIC_ENDPOINT_URL", None)
    monkeypatch.setattr(s3_module, "_BUCKET_NAME", BUCKET)
    monkeypatch.setattr(router_module, "_s3_client", s3_module.S3Client())
    s3 = boto3.client("s3", endpoint_url=os.environ["VCOS_TEST_S3_ENDPOINT"], region_name="us-east-1")
    try:
        s3.create_bucket(Bucket=BUCKET)
    except Exception as exc:  # noqa: BLE001 — already exists
        if "exist" not in str(exc).lower() and "Owned" not in type(exc).__name__:
            raise
    admin = await provisioned_admin()
    engine = service_engine("ingestion")
    suffix = uuid.uuid4().hex[:8]
    startup, vc = f"startup-sandbox:{suffix}", f"vc-{suffix}"
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)

    async def _user(request: Request) -> CurrentUser:
        return CurrentUser(sub="u1", tenant_id=request.headers["x-test-tenant"], email="u@example.com",
                           roles=["admin"], name="u")

    app.dependency_overrides[get_current_user] = _user
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=120)
    async with admin.begin() as conn:                        # the founder accepted the current terms (F04-NR-07)
        for doc, ver in CONSENT_DOCUMENTS.items():
            await conn.execute(text("INSERT INTO consent_records (id, tenant_id, user_id, document, version) "
                                    "VALUES (gen_random_uuid(), :t, 'u1', :d, :v)"), {"t": startup, "d": doc, "v": ver})
    try:
        yield dict(client=client, s3=s3, admin=admin, engine=engine, startup=startup, vc=vc)
    finally:
        await client.aclose()
        await engine.dispose()
        async with admin.begin() as conn:
            keys = (await conn.execute(text("SELECT s3_key FROM raw_documents WHERE tenant_id IN (:a, :b)"),
                                       {"a": startup, "b": vc})).scalars().all()
            await conn.execute(text("DELETE FROM ingestion_jobs WHERE tenant_id IN (:a, :b)"), {"a": startup, "b": vc})
            await conn.execute(text("DELETE FROM consent_records WHERE tenant_id = :a"), {"a": startup})
            # superuser: allowed by the startup-document trigger (like tenant erasure)
            await conn.execute(text("DELETE FROM raw_documents WHERE tenant_id IN (:a, :b)"), {"a": startup, "b": vc})
        await admin.dispose()
        for key in keys:
            s3.delete_object(Bucket=BUCKET, Key=key)


async def _upload(env, tenant, data: bytes, name="deck.txt", replaces=None):
    c, h = env["client"], {"x-test-tenant": tenant}
    if tenant.startswith("startup-sandbox:"):              # F04-NR-09: startups upload PDFs here
        name = name.rsplit(".", 1)[0] + ".pdf"
        if not data.startswith(b"%PDF"):
            data = simple_pdf(data.decode("utf-8", "replace"))
    presign = await c.post("/v1/upload/presign", headers=h, json={"filename": name, "content_type": "text/plain"})
    assert presign.status_code == 200, presign.text
    key = presign.json()["s3_key"]
    env["s3"].put_object(Bucket=BUCKET, Key=key, Body=data)
    body = {"s3_key": key, "source_type": "file_upload", "source_ref": name}
    if replaces:
        body["replaces_document_id"] = str(replaces)
    return key, await c.post("/v1/upload/confirm", headers=h, json=body)


async def _row(env, doc_id):
    async with env["admin"].connect() as conn:
        return (await conn.execute(text(
            "SELECT s3_key, content_hash, parsed_text, version_number, version_root_id, previous_version_id "
            "FROM raw_documents WHERE id = :id"), {"id": doc_id})).one()


@pytest.mark.asyncio
async def test_versions_are_added_never_edited_and_the_original_cannot_be_overwritten(env):
    s = env["startup"]
    upload_key, r = await _upload(env, s, V1)
    assert r.status_code == 202 and r.json()["status"] == "completed", r.text
    v1 = uuid.UUID(r.json()["document_id"])
    row1 = await _row(env, v1)
    assert row1.s3_key.startswith(f"tenants/{s}/documents/") and row1.s3_key != upload_key
    assert env["s3"].get_object(Bucket=BUCKET, Key=row1.s3_key)["Body"].read() == V1
    # the old presigned upload target is gone; writing there again cannot reach the stored original
    env["s3"].put_object(Bucket=BUCKET, Key=upload_key, Body=b"tampered after evaluation")
    assert env["s3"].get_object(Bucket=BUCKET, Key=row1.s3_key)["Body"].read() == V1

    _, r2 = await _upload(env, s, V2, replaces=v1)
    assert r2.status_code == 202, r2.text
    body = r2.json()
    v2 = uuid.UUID(body["document_id"])
    assert (body["status"], body["version_number"], body["previous_version_id"]) == ("completed", 2, str(v1))
    assert "earlier versions are kept" in body["message"]
    row2 = await _row(env, v2)
    assert (row2.version_number, row2.version_root_id, row2.previous_version_id) == (2, v1, v1)
    assert await _row(env, v1) == row1                                        # v1 untouched

    # only the latest version can be replaced; identical content makes no version
    _, again = await _upload(env, s, b"v3 based on v1", replaces=v1)
    assert again.status_code == 409 and "newer version" in again.json()["detail"]
    _, dup = await _upload(env, s, V1, replaces=v2)
    assert dup.json()["status"] == "skipped_duplicate"

    listed = (await env["client"].get("/v1/documents", headers={"x-test-tenant": s})).json()
    assert listed["add_only"] is True and [d["id"] for d in listed["items"]] == [str(v2)]
    history = (await env["client"].get(f"/v1/documents/{v2}/versions", headers={"x-test-tenant": s})).json()
    assert [(h["version_number"], h["has_newer_version"]) for h in history] == [(2, False), (1, True)]
    assert all("s3_key" not in h and "parsed_text" not in h for h in history)     # metadata only


@pytest.mark.asyncio
async def test_another_tenants_document_and_policies_cannot_be_replaced(env):
    _, r = await _upload(env, env["vc"], b"Fund A internal notes on Helios Grid.\n")
    foreign = r.json()["document_id"]
    _, r2 = await _upload(env, env["startup"], b"Replacement attempt.\n", replaces=foreign)
    assert r2.status_code == 404
    for path in (f"/v1/documents/{foreign}/versions",):
        assert (await env["client"].get(path, headers={"x-test-tenant": env["startup"]})).status_code == 404
    async with env["admin"].begin() as conn:                     # a policy row (as the policy route will create)
        policy = uuid.uuid4()
        await conn.execute(text(
            "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, parsed_text, "
            "metadata_json, content_hash, status, doc_type) VALUES (:id, :t, 'policy', 'policy.txt', "
            "'tenants/x/documents/p', 'txt', 'Policy', '{}', :h, 'parsed', 'fund_policy')"),
            {"id": policy, "t": env["vc"], "h": uuid.uuid4().hex * 2})
    _, r3 = await _upload(env, env["vc"], b"A new policy text.\n", replaces=policy)
    assert r3.status_code == 409 and "Fund policies page" in r3.json()["detail"]


@pytest.mark.asyncio
async def test_the_database_refuses_changing_or_deleting_a_startup_document(env):
    _, r = await _upload(env, env["startup"], b"Startup deck for the lock test.\n")
    doc = r.json()["document_id"]
    factory = make_tenant_sessionmaker(env["engine"])
    for statement in ("UPDATE raw_documents SET s3_key = 'tenants/x/raw/evil' WHERE id = :id",
                      "UPDATE raw_documents SET parsed_text = 'rewritten' WHERE id = :id",
                      "UPDATE raw_documents SET doc_type = 'fund_policy' WHERE id = :id",
                      "DELETE FROM raw_documents WHERE id = :id"):
        with pytest.raises(DBAPIError) as err:
            async with tenant_session(env["startup"], factory) as db:
                await db.execute(text(statement), {"id": doc})
        assert "startup workspace documents cannot be" in str(err.value.orig)
    async with tenant_session(env["startup"], factory) as db:     # processing columns may still change
        await db.execute(text("UPDATE raw_documents SET status = 'parsed', error = NULL WHERE id = :id"), {"id": doc})
    # a VC workspace's document is not locked by this trigger (retention etc. still apply there)
    _, rv = await _upload(env, env["vc"], b"VC document for the lock test.\n")
    async with tenant_session(env["vc"], factory) as db:
        await db.execute(text("UPDATE raw_documents SET doc_type = 'report' WHERE id = :id"),
                         {"id": rv.json()["document_id"]})


@pytest.mark.asyncio
async def test_startup_upload_rules_type_consent_and_size(env):
    """F04-NR-07/09 (owner decision 2026-11-23): PDF/PPTX/DOCX/XLSX only, current consent required,
    at most 25 MB; a VC workspace is not affected by these startup rules."""
    c, s = env["client"], env["startup"]
    r = await c.post("/v1/upload/presign", headers={"x-test-tenant": s},
                     json={"filename": "notes.txt", "content_type": "text/plain"})
    assert r.status_code == 415 and "PDF" in r.json()["detail"]
    for name in ("deck.pdf", "deck.PPTX", "plan.docx", "model.xlsx"):
        r = await c.post("/v1/upload/presign", headers={"x-test-tenant": s},
                         json={"filename": name, "content_type": "application/octet-stream"})
        assert r.status_code == 200, name
    # (no consent: test_startup_upload_without_current_consent_is_refused)
    # too large: 25 MB + 1 byte is refused and the object is removed
    big = await c.post("/v1/upload/presign", headers={"x-test-tenant": s},
                       json={"filename": "big.pdf", "content_type": "application/pdf"})
    big_key = big.json()["s3_key"]
    env["s3"].put_object(Bucket=BUCKET, Key=big_key, Body=b"%PDF-1.4\n" + b"0" * (25 * 1024 * 1024))
    r = await c.post("/v1/upload/confirm", headers={"x-test-tenant": s},
                     json={"s3_key": big_key, "source_type": "file_upload", "source_ref": "big.pdf"})
    assert r.status_code == 413 and "25 MB" in r.json()["detail"]
    with pytest.raises(Exception):
        env["s3"].head_object(Bucket=BUCKET, Key=big_key)
    # VC workspace: other file types are still accepted
    r = await c.post("/v1/upload/presign", headers={"x-test-tenant": env["vc"]},
                     json={"filename": "notes.txt", "content_type": "text/plain"})
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_startup_upload_without_current_consent_is_refused(env):
    async with env["admin"].begin() as conn:
        await conn.execute(text("DELETE FROM consent_records WHERE tenant_id = :t"), {"t": env["startup"]})
    _, r = await _upload(env, env["startup"], b"Deck without consent.")
    assert r.status_code == 403 and "Accept the current terms" in r.json()["detail"]
