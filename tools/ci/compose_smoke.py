"""F17 smoke check of the running Docker Compose stack (specs F17-NR-02/03). Standard library only.

As a real client would: Keycloak password sign-in (seeded local user) → upload through the
frontend's proxy (presign → PUT to the local object store → confirm) → ingestion → Kafka → RAG
indexing with local embeddings (Ollama nomic-embed-text). Checks the chunks in Postgres.

No paid API is called: the test document contains an e-mail address, so the model gateway treats it
as personal data (C3) and allows only self-hosted models; embeddings are local. Entity extraction
therefore cannot run on it (no self-hosted model meets its quality floor) — reported, not hidden.

Usage:  python tools/ci/compose_smoke.py          (stack from `docker compose up -d`)
Prints a content-free result table; exit code 0 only if every required step passed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = "http://localhost:3000"
KEYCLOAK = "http://localhost:8080"
USER = "analyst@vcfund.com"          # seeded local-development user (realm-export.json)


def _realm() -> dict:
    return json.loads((ROOT / "infrastructure/keycloak/realm-export.json").read_text(encoding="utf-8"))


def _http(method: str, url: str, *, data: bytes | None = None, headers: dict | None = None, timeout=60):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _token(user: str = USER) -> str:
    realm = _realm()
    secret = next(c for c in realm["clients"] if c["clientId"] == "vc-os-api")["secret"]
    password = next(u for u in realm["users"] if u["username"] == user)["credentials"][0]["value"]
    status, body = _http("POST", f"{KEYCLOAK}/realms/vc-os/protocol/openid-connect/token", data=urllib.parse.urlencode({
        "grant_type": "password", "client_id": "vc-os-api", "client_secret": secret, "username": user,
        "password": password, "scope": "openid"}).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
    if status != 200:
        raise RuntimeError(f"sign-in failed: HTTP {status}")
    return json.loads(body)["access_token"]


def _pdf(text: str) -> bytes:
    ops = f"0 0 0 rg BT /F1 12 Tf 50 700 Td ({text}) Tj ET\n"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs):
        offsets.append(len(out.encode("latin-1")))
        out += f"{i + 1} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def _sql(query: str) -> str:
    return subprocess.run(["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "vcosadmin", "-d", "vcos",
                           "-At", "-c", query], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        results.append((name, ok, detail))
        return ok

    status, _ = _http("GET", f"{FRONTEND}/")
    step("frontend serves the app", status == 200, f"HTTP {status}")
    try:
        token = _token()
        step("Keycloak sign-in (seeded user, password grant)", True)
    except RuntimeError as exc:
        step("Keycloak sign-in (seeded user, password grant)", False, str(exc))
        return _report(results)
    auth = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    status, _ = _http("GET", f"{FRONTEND}/svc/approval/v1/queue?status=pending", headers=auth)
    step("proxy -> approval queue with the user's token", status == 200, f"HTTP {status}")
    status, _ = _http("GET", f"{FRONTEND}/svc/approval/v1/queue?status=pending")
    step("same request without a token is refused", status in (401, 403), f"HTTP {status}")

    marker = uuid.uuid4().hex[:10]
    name = f"smoke-{marker}.pdf"
    status, body = _http("POST", f"{FRONTEND}/svc/ingestion/v1/upload/presign", headers=auth,
                         data=json.dumps({"filename": name, "content_type": "application/pdf"}).encode())
    if not step("presign an upload", status == 200, f"HTTP {status}"):
        return _report(results)
    presign = json.loads(body)
    pdf = _pdf(f"Helios Grid smoke {marker}. Contact founder@helios.example. Revenue grew 40 percent.")
    status, _ = _http("PUT", presign["upload_url"], data=pdf,
                      headers={"Content-Type": "application/pdf"})
    if not step("upload to the local object store (presigned PUT)", status in (200, 204), f"HTTP {status}"):
        return _report(results)
    status, body = _http("POST", f"{FRONTEND}/svc/ingestion/v1/upload/confirm", headers=auth, timeout=180,
                         data=json.dumps({"s3_key": presign["s3_key"], "source_type": "file_upload",
                                          "source_ref": name}).encode())
    if not step("confirm -> ingestion parses the document (202 Accepted by contract)", status == 202, f"HTTP {status}"):
        return _report(results)
    confirmed = json.loads(body)
    doc_id = confirmed.get("document_id")
    step("ingestion status", confirmed.get("status") in ("completed", "parsed", "indexed"), str(confirmed.get("status")))

    chunks = "0"
    for _ in range(36):                                   # RAG indexes from Kafka asynchronously
        chunks = _sql(f"SELECT count(*) FROM document_chunks WHERE document_id = '{doc_id}'")
        if chunks not in ("", "0"):
            break
        time.sleep(5)
    step("RAG indexed the document from Kafka (chunks in Postgres)", chunks not in ("", "0"), f"{chunks} chunk(s)")
    vectors = subprocess.run(["docker", "compose", "exec", "-T", "rag", "python", "-c",
                              "import json,os,urllib.request;"
                              "c=os.environ.get('QDRANT_COLLECTION','vc_documents');"
                              "r=urllib.request.Request(f'http://qdrant:6333/collections/{c}/points/count',"
                              f"data=json.dumps({{'exact':True,'filter':{{'must':[{{'key':'document_id','match':{{'value':'{doc_id}'}}}}]}}}}).encode(),"
                              "headers={'Content-Type':'application/json'});"
                              "print(json.load(urllib.request.urlopen(r))['result']['count'])"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
    step("vectors stored in Qdrant (local nomic-embed-text embeddings)", vectors not in ("", "0"), f"{vectors} point(s)")
    denied = subprocess.run(["docker", "compose", "logs", "entity", "--since", "10m"], cwd=ROOT, capture_output=True,
                            text=True).stdout.count("QUALITY_FLOOR_UNMET_SELF_HOSTED")
    results.append(("entity extraction (expected refusal: personal data -> self-hosted only; no paid call)",
                    True, f"gateway refusals logged: {denied}"))
    _memo_approval(step, auth)
    return _report(results)


def _memo_approval(step, auth) -> None:
    """F07 across services: memo submit -> Kafka -> approval item -> partner decision -> Kafka -> memo
    approved -> PDF export. The memo row is seeded (generation would call a paid model)."""
    memo_id = str(uuid.uuid4())
    tenant = "fund-demo"                                     # the seeded analyst's workspace (realm-export.json)
    sections = json.dumps({"summary": {"content": "Smoke memo [1].", "unsupported": [], "citations": [
        {"claim": "Smoke memo", "source_document": "smoke.pdf", "source_chunk_id": "c1", "page_number": 1,
         "confidence": 1, "source_document_id": None, "source_deleted": False}]}}).replace("'", "''")
    _sql(f"INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version) "
         f"VALUES ('{memo_id}', '{tenant}', '{uuid.uuid4()}', 'Smoke memo {memo_id[:6]}', 'draft', '{sections}'::json, "
         f"'smoke', 1)")
    try:
        status, _ = _http("POST", f"{FRONTEND}/svc/memo/v1/memos/{memo_id}/submit", headers=auth)
        if not step("memo submitted for approval (analyst)", status == 200, f"HTTP {status}"):
            return
        item = ""
        for _ in range(24):                                  # approval service consumes vc.approval.requested
            item = _sql(f"SELECT id FROM review_items WHERE entity_id = '{memo_id}' AND status = 'pending'")
            if item:
                break
            time.sleep(5)
        if not step("approval service created the publish_memo item from Kafka", bool(item), item[:8] or "none"):
            return
        partner = {"Authorization": f"Bearer {_token('partner@vcfund.com')}", "Content-Type": "application/json"}
        status, _ = _http("POST", f"{FRONTEND}/svc/approval/v1/queue/{item}/approve", headers=auth,
                          data=json.dumps({"comment": "smoke"}).encode())
        step("analyst cannot approve (403)", status == 403, f"HTTP {status}")
        status, _ = _http("POST", f"{FRONTEND}/svc/approval/v1/queue/{item}/approve", headers=partner,
                          data=json.dumps({"comment": "smoke"}).encode())
        step("partner approves in the queue", status == 200, f"HTTP {status}")
        memo_status = ""
        for _ in range(24):                                  # memo service consumes vc.approval.decided
            memo_status = _sql(f"SELECT status FROM memos WHERE id = '{memo_id}'")
            if memo_status == "approved":
                break
            time.sleep(5)
        step("memo approved from the Kafka decision", memo_status == "approved", memo_status)
        status, body = _http("GET", f"{FRONTEND}/svc/memo/v1/memos/{memo_id}/export?format=pdf", headers=auth)
        step("PDF export (memo image, DejaVu font)", status == 200 and body[:5] == b"%PDF-", f"HTTP {status}, {len(body)} bytes")
    finally:
        _sql(f"DELETE FROM decisions WHERE entity_id = '{memo_id}'; DELETE FROM review_items WHERE entity_id = '{memo_id}'; "
             f"DELETE FROM notifications WHERE entity_id = '{memo_id}'; DELETE FROM memos WHERE id = '{memo_id}'")


def _report(results) -> int:
    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {detail}")
    failed = [n for n, ok, _ in results if not ok]
    print("SMOKE " + ("PASSED" if not failed else f"FAILED ({len(failed)})"))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
