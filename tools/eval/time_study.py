"""Time study: how long VC-OS takes for each role's routine steps, measured on the RUNNING compose stack
(real Keycloak, services, Kafka, Postgres, Qdrant, ClamAV, local Ollama embeddings). No paid API is called.

Measured per run (wall-clock seconds, the system's part only — not human reading or decision time):
  vc_analyst      PDF upload → stored (virus scan, parse, PII/hidden-text checks) and → searchable (RAG chunks)
  vc_partner      memo submitted → item in the approval queue; decision → memo approved; PDF export
  vc_admin        add a user to the firm (Keycloak account + role, temporary password)
  platform_admin  create a new VC-firm tenant with its first admin
Founder steps on the compose stack need a self-registered account (e-mail verification), so the founder
numbers come from the recorded F04/F05 measurements (see docs/TIME_STUDY.md), not from this script.

Writes evals/time_study/time-study-<date>.json (timings only, no content).
    python tools/eval/time_study.py --runs 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "ci"))
import compose_smoke as smoke  # noqa: E402

KC = "http://localhost:8080"


def _wait(check, timeout=180.0, every=0.5):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if check():
            return time.monotonic() - start
        time.sleep(every)
    return None


def analyst(auth) -> dict:
    marker = uuid.uuid4().hex[:10]
    name = f"timestudy-{marker}.pdf"
    pdf = smoke._pdf(f"Helios Grid {marker}. Revenue grew 40 percent. 14 paying installers. Seed round of 2M USD.")
    t0 = time.monotonic()
    status, body = smoke._http("POST", f"{smoke.FRONTEND}/svc/ingestion/v1/upload/presign", headers=auth,
                               data=json.dumps({"filename": name, "content_type": "application/pdf"}).encode())
    assert status == 200, status
    presign = json.loads(body)
    status, _ = smoke._http("PUT", presign["upload_url"], data=pdf, headers={"Content-Type": "application/pdf"})
    assert status in (200, 204), status
    status, body = smoke._http("POST", f"{smoke.FRONTEND}/svc/ingestion/v1/upload/confirm", headers=auth, timeout=180,
                               data=json.dumps({"s3_key": presign["s3_key"], "source_type": "file_upload",
                                                "source_ref": name}).encode())
    stored = time.monotonic() - t0
    doc = json.loads(body).get("document_id")
    assert status == 202 and doc, (status, body[:200])
    searchable = _wait(lambda: smoke._sql(f"SELECT count(*) FROM document_chunks WHERE document_id = '{doc}'") not in ("", "0"))
    total = stored + searchable if searchable is not None else None
    return {"upload_to_stored_s": round(stored, 2), "upload_to_searchable_s": round(total, 2) if total else None}


def partner(auth) -> dict:
    memo_id, tenant = str(uuid.uuid4()), "fund-demo"
    sections = json.dumps({"summary": {"content": "Time-study memo [1].", "unsupported": [], "citations": [
        {"claim": "Time-study memo", "source_document": "ts.pdf", "source_chunk_id": "c1", "page_number": 1,
         "confidence": 1, "source_document_id": None, "source_deleted": False}]}}).replace("'", "''")
    smoke._sql(f"INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version) "
               f"VALUES ('{memo_id}', '{tenant}', '{uuid.uuid4()}', 'Time study {memo_id[:6]}', 'draft', '{sections}'::json, 'ts', 1)")
    try:
        t0 = time.monotonic()
        status, _ = smoke._http("POST", f"{smoke.FRONTEND}/svc/memo/v1/memos/{memo_id}/submit", headers=auth)
        assert status == 200, status
        item_box = {}

        def _item():
            item_box["id"] = smoke._sql(f"SELECT id FROM review_items WHERE entity_id = '{memo_id}' AND status = 'pending'")
            return bool(item_box["id"])
        queued = _wait(_item)
        to_queue = time.monotonic() - t0
        assert queued is not None
        p = {"Authorization": f"Bearer {smoke._token('partner@vcfund.com')}", "Content-Type": "application/json"}
        t1 = time.monotonic()
        status, _ = smoke._http("POST", f"{smoke.FRONTEND}/svc/approval/v1/queue/{item_box['id']}/approve", headers=p,
                                data=json.dumps({"comment": "time study"}).encode())
        assert status == 200, status
        applied = _wait(lambda: smoke._sql(f"SELECT status FROM memos WHERE id = '{memo_id}'") == "approved")
        to_applied = time.monotonic() - t1
        t2 = time.monotonic()
        status, body = smoke._http("GET", f"{smoke.FRONTEND}/svc/memo/v1/memos/{memo_id}/export?format=pdf", headers=auth)
        export = time.monotonic() - t2
        assert status == 200 and body[:5] == b"%PDF-"
        return {"submit_to_queue_s": round(to_queue, 2), "decision_to_applied_s": round(to_applied, 2) if applied is not None else None,
                "pdf_export_s": round(export, 2)}
    finally:
        smoke._sql(f"DELETE FROM decisions WHERE entity_id = '{memo_id}'; DELETE FROM review_items WHERE entity_id = '{memo_id}'; "
                   f"DELETE FROM notifications WHERE entity_id = '{memo_id}'; DELETE FROM memos WHERE id = '{memo_id}'")


def _kc_admin_token() -> str:
    secret = next(c for c in smoke._realm()["clients"] if c["clientId"] == "vcos-iam-admin")["secret"]
    import urllib.parse
    status, body = smoke._http("POST", f"{KC}/realms/vc-os/protocol/openid-connect/token",
                               data=urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": "vcos-iam-admin",
                                                            "client_secret": secret}).encode(),
                               headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert status == 200, status
    return json.loads(body)["access_token"]


def _kc_delete(user_id: str) -> None:
    smoke._http("DELETE", f"{KC}/admin/realms/vc-os/users/{user_id}", headers={"Authorization": f"Bearer {_kc_admin_token()}"})


def vc_admin() -> dict:
    a = {"Authorization": f"Bearer {smoke._token('admin@vcfund.com')}", "Content-Type": "application/json"}
    email = f"timestudy-{uuid.uuid4().hex[:8]}@e2e.example"
    t0 = time.monotonic()
    status, body = smoke._http("POST", f"{smoke.FRONTEND}/svc/iam/v1/tenant/users", headers=a,
                               data=json.dumps({"email": email, "first_name": "Time", "last_name": "Study", "role": "viewer"}).encode())
    took = time.monotonic() - t0
    assert status == 201, (status, body[:200])
    _kc_delete(json.loads(body)["user"]["id"])
    return {"add_user_s": round(took, 2)}


def platform_admin() -> dict:
    p = {"Authorization": f"Bearer {smoke._token('platform-admin@vcos.local')}", "Content-Type": "application/json"}
    tid = f"timestudy-{uuid.uuid4().hex[:8]}"
    t0 = time.monotonic()
    status, body = smoke._http("POST", f"{smoke.FRONTEND}/svc/iam/v1/platform/tenants", headers=p, data=json.dumps({
        "tenant_id": tid, "display_name": "Time Study Capital", "plan": "standard", "admin_email": f"{tid}@e2e.example",
        "admin_first_name": "Time", "admin_last_name": "Study"}).encode())
    took = time.monotonic() - t0
    assert status == 201, (status, body[:200])
    _kc_delete(json.loads(body)["admin"]["id"])
    smoke._sql(f"DELETE FROM tenant_settings WHERE tenant_id = '{tid}'; DELETE FROM iam_audit_log WHERE tenant_id = '{tid}'; "
               f"DELETE FROM platform_tenants WHERE subject_tenant_id = '{tid}'")
    return {"create_tenant_s": round(took, 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()
    auth = {"Authorization": f"Bearer {smoke._token()}", "Content-Type": "application/json"}
    raw: dict[str, list[dict]] = {"vc_analyst": [], "vc_partner": [], "vc_admin": [], "platform_admin": []}
    for _ in range(args.runs):
        raw["vc_analyst"].append(analyst(auth))
        raw["vc_partner"].append(partner(auth))
        raw["vc_admin"].append(vc_admin())
        raw["platform_admin"].append(platform_admin())
    summary = {}
    for role, runs in raw.items():
        keys = sorted({k for r in runs for k in r})
        summary[role] = {k: {"median_s": statistics.median([r[k] for r in runs if r.get(k) is not None]),
                             "max_s": max(r[k] for r in runs if r.get(k) is not None)} for k in keys}
    record = {"date": dt.date.today().isoformat(), "runs": args.runs, "stack": "docker compose (local laptop, CPU-only)",
              "paid_api_calls": 0, "summary": summary, "raw": raw}
    out = ROOT / "evals" / "time_study" / f"time-study-{record['date']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("written", out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
