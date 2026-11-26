"""Test helper: put text into a tenant's RAG index the ONLY way the product allows (F30-NR-23).

upload presign (ingestion, caller's token) → object written to the test S3-compatible store at the
presigned key → confirm (ingestion parses it and runs the F02 scans: injection, hidden text,
C4/quarantine) → ``vc.ingestion.raw`` on Kafka → the RAG consumer embeds (AI guard: foreign
canaries refused) and indexes. Replaces the removed ``POST /v1/index`` route (2026-11-22).

The object is written with boto3 instead of the presigned PUT because the presigned URL is signed
for the browser's host (``localhost``), which a test container cannot reach; the key is the one
ingestion issued for the caller's tenant, so the confirm step checks it exactly as for a browser.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid

import httpx

# The bucket the e2e stack's ingestion service uses (tools/ci/agent_e2e_stack.ps1 $uiBucket).
E2E_BUCKET = "vcos-ui-e2e"


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _s3():
    import boto3

    return boto3.client("s3", endpoint_url=os.environ["VCOS_TEST_S3_ENDPOINT"], region_name="us-east-1",
                        aws_access_key_id=os.environ.get("VCOS_TEST_S3_KEY", "vcostest"),
                        aws_secret_access_key=os.environ.get("VCOS_TEST_S3_SECRET", "vcostest"))


async def ingest_text(token: str, text: str, *, filename: str | None = None, timeout: float = 120.0) -> dict:
    """Upload ``text`` as a .txt file for the token's tenant. Returns ingestion's confirm body
    (``document_id``, ``status``) plus ``s3_key``."""
    ingestion = os.environ["VCOS_TEST_INGESTION_URL"]
    name = filename or f"e2e-{uuid.uuid4().hex[:8]}.txt"
    async with httpx.AsyncClient(timeout=timeout) as http:
        presign = await http.post(f"{ingestion}/v1/upload/presign", headers=_auth(token),
                                  json={"filename": name, "content_type": "text/plain"})
        presign.raise_for_status()
        key = presign.json()["s3_key"]
        await asyncio.to_thread(_s3().put_object, Bucket=E2E_BUCKET, Key=key, Body=text.encode("utf-8"),
                                ContentType="text/plain")
        confirm = await http.post(f"{ingestion}/v1/upload/confirm", headers=_auth(token),
                                  json={"s3_key": key, "source_type": "file_upload", "source_ref": name})
    body = confirm.json() if confirm.headers.get("content-type", "").startswith("application/json") else {}
    return {**body, "s3_key": key, "http_status": confirm.status_code}


async def wait_for_chunks(rag_url: str, token: str, document_id: str, *, timeout: float = 120.0) -> list[dict]:
    """Poll the RAG service until the document has chunks (the consumer indexes asynchronously)."""
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=30) as http:
        while True:
            r = await http.get(f"{rag_url}/v1/documents/{document_id}/chunks", headers=_auth(token))
            if r.status_code == 200 and r.json():
                return r.json()
            if time.monotonic() > deadline:
                return []
            await asyncio.sleep(2)


def delete_objects(keys: list[str]) -> None:
    s3 = _s3()
    for key in keys:
        try:
            s3.delete_object(Bucket=E2E_BUCKET, Key=key)
        except Exception:  # noqa: BLE001 — cleanup is best effort
            pass
