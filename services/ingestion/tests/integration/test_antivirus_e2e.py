"""Virus scanning of every upload (owner decision 2026-11-23: ClamAV for all uploads, VC firms and
founders) against a REAL ClamAV (clamd 1.5.3, tools/ci/test_stores.ps1) and the real ingestion API as
``svc_ingestion`` (RLS) with a real S3-compatible store.

The infected file is the standard EICAR test string (harmless; every scanner reports it), assembled at
run time (shared/testing_antivirus.py). The "scanner down" case uses a real closed port — a real
connection failure, not a fake scanner.

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_CLAMAV, VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP,
VCOS_TEST_S3_ENDPOINT.
"""

import os
import socket
import uuid

import boto3
import httpx
import pytest
from fastapi import Request
from sqlalchemy import text

import app.api.router as router_module
import app.core.s3_client as s3_module
from app.core.antivirus import ClamAV, ScanUnavailable, parse_reply
from shared.auth.middleware import CurrentUser, get_current_user
from shared.observability.metrics import ANTIVIRUS_SCANS_TOTAL, UPLOADS_REFUSED_TOTAL
from shared.tenancy.consent import CONSENT_DOCUMENTS
from shared.testing_antivirus import eicar
from shared.testing_documents import simple_pdf
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

BUCKET = "vcos-antivirus-test"


def _scanner() -> ClamAV:
    require_live("VCOS_TEST_CLAMAV")
    host, _, port = os.environ["VCOS_TEST_CLAMAV"].rpartition(":")
    return ClamAV(host=host, port=int(port), timeout=120)


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()                                   # nothing listens there any more
    return port


def _count(counter, **labels) -> float:
    return counter.labels(**labels)._value.get()


# ------------------------------------------------------------------ the scanner itself
@pytest.mark.asyncio
async def test_real_clamav_finds_the_test_virus_and_passes_a_clean_document():
    av = _scanner()
    infected_before = _count(ANTIVIRUS_SCANS_TOTAL, outcome="infected")
    bad = await av.scan(eicar())
    assert not bad.clean and "eicar" in (bad.signature or "").lower()
    assert _count(ANTIVIRUS_SCANS_TOTAL, outcome="infected") == infected_before + 1
    good = await av.scan(simple_pdf("Helios Grid pitch deck. ARR 1.2M USD."))
    assert good.clean and good.signature is None


@pytest.mark.asyncio
async def test_no_verdict_means_refused_fail_closed():
    require_live("VCOS_TEST_CLAMAV")
    errors_before = _count(ANTIVIRUS_SCANS_TOTAL, outcome="error")
    with pytest.raises(ScanUnavailable) as down:
        await ClamAV(host="127.0.0.1", port=_closed_port(), timeout=10).scan(b"anything")
    assert down.value.reason == "unreachable"
    with pytest.raises(ScanUnavailable) as unset:
        await ClamAV(host="", port=3310).scan(b"anything")
    assert unset.value.reason == "not_configured"
    assert _count(ANTIVIRUS_SCANS_TOTAL, outcome="error") == errors_before + 2
    # replies that are not an explicit verdict are not treated as clean
    for reply in ("", "stream: ERROR", "INSTREAM size limit exceeded. ERROR"):
        with pytest.raises(ScanUnavailable):
            parse_reply(reply)


@pytest.mark.asyncio
async def test_a_file_over_the_scanner_limit_is_refused_not_passed():
    av = _scanner()
    with pytest.raises(ScanUnavailable) as big:
        await av.scan(b"0" * (100 * 1024 * 1024 + 1024))        # clamd StreamMaxLength=100M
    assert big.value.reason == "size_limit"


# ------------------------------------------------------------------ through the upload API
@pytest.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_CLAMAV", "VCOS_TEST_DATABASE_URL", "VCOS_TEST_KAFKA_BOOTSTRAP", "VCOS_TEST_S3_ENDPOINT")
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
    startup, vc = f"startup-sandbox:{suffix}", f"vc-av-{suffix}"
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)

    async def _user(request: Request) -> CurrentUser:
        return CurrentUser(sub="u1", tenant_id=request.headers["x-test-tenant"], email="u@example.com",
                           roles=["admin"], name="u")

    app.dependency_overrides[get_current_user] = _user
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=180)
    async with admin.begin() as conn:
        for doc, ver in CONSENT_DOCUMENTS.items():
            await conn.execute(text("INSERT INTO consent_records (id, tenant_id, user_id, document, version) "
                                    "VALUES (gen_random_uuid(), :t, 'u1', :d, :v)"), {"t": startup, "d": doc, "v": ver})
    try:
        yield dict(client=client, s3=s3, admin=admin, startup=startup, vc=vc)
    finally:
        await client.aclose()
        await engine.dispose()
        async with admin.begin() as conn:
            keys = (await conn.execute(text("SELECT s3_key FROM raw_documents WHERE tenant_id IN (:a, :b)"),
                                       {"a": startup, "b": vc})).scalars().all()
            await conn.execute(text("DELETE FROM ingestion_jobs WHERE tenant_id IN (:a, :b)"), {"a": startup, "b": vc})
            await conn.execute(text("DELETE FROM consent_records WHERE tenant_id = :a"), {"a": startup})
            await conn.execute(text("DELETE FROM raw_documents WHERE tenant_id IN (:a, :b)"), {"a": startup, "b": vc})
        await admin.dispose()
        for key in keys:
            s3.delete_object(Bucket=BUCKET, Key=key)


async def _upload(env, tenant: str, name: str, data: bytes):
    c, h = env["client"], {"x-test-tenant": tenant}
    presign = await c.post("/v1/upload/presign", headers=h, json={"filename": name, "content_type": "application/pdf"})
    assert presign.status_code == 200, presign.text
    key = presign.json()["s3_key"]
    env["s3"].put_object(Bucket=BUCKET, Key=key, Body=data)
    return key, await c.post("/v1/upload/confirm", headers=h,
                             json={"s3_key": key, "source_type": "file_upload", "source_ref": name})


def _gone(env, key: str) -> bool:
    try:
        env["s3"].head_object(Bucket=BUCKET, Key=key)
    except Exception:  # noqa: BLE001 — 404
        return True
    return False


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["vc", "startup"])
async def test_an_infected_upload_is_refused_deleted_and_never_stored(env, who):
    tenant = env[who]
    refused_before = _count(UPLOADS_REFUSED_TOTAL, reason="malware")
    key, r = await _upload(env, tenant, "deck.pdf", eicar())
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "rejected_malware" and body["document_id"] is None
    assert "malware" in body["message"] and "nothing was stored" in body["message"]
    assert _gone(env, key)                                                  # the upload object was deleted
    async with env["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM raw_documents WHERE tenant_id = :t"),
                                   {"t": tenant})).scalar() == 0
        job = (await conn.execute(text("SELECT status, error, document_id FROM ingestion_jobs WHERE id = :j"),
                                  {"j": body["job_id"]})).one()
    assert job.status == "rejected_malware" and job.error.startswith("malware:") and job.document_id is None
    assert _count(UPLOADS_REFUSED_TOTAL, reason="malware") == refused_before + 1

    # a clean document from the same workspace still goes through
    _, ok = await _upload(env, tenant, "clean.pdf", simple_pdf(f"Clean deck {uuid.uuid4().hex}. ARR 2M USD."))
    assert ok.json()["status"] == "completed", ok.text


@pytest.mark.asyncio
async def test_uploads_are_refused_while_the_scanner_is_down(env, monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", str(_closed_port()))
    key, r = await _upload(env, env["vc"], "board-update.pdf", simple_pdf("Board update Q3. Revenue 3M USD."))
    body = r.json()
    assert body["status"] == "scan_unavailable" and body["document_id"] is None
    assert "Virus scanning is unavailable" in body["message"]
    assert _gone(env, key)
    async with env["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM raw_documents WHERE tenant_id = :t"),
                                   {"t": env["vc"]})).scalar() == 0
        assert (await conn.execute(text("SELECT status FROM ingestion_jobs WHERE id = :j"),
                                   {"j": body["job_id"]})).scalar() == "scan_unavailable"
