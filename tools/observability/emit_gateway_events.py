"""Produce real F19 gateway / usage events and serve their metrics (no paid API is called).

Used by tools/observability/verify_gateway_alerts.ps1: a real Prometheus scrapes this process and
evaluates infrastructure/docker/prometheus/rules/vcos-ai.rules.yml. Every event goes through
production code (rule R-EV-08):

  quality floor  an analyst's extraction_precise request whose content contains personal data
                 (an e-mail address → C3) is refused by the real routing policy: no self-hosted
                 model meets the measured floor → QUALITY_FLOOR_UNMET_SELF_HOSTED (no model call)
  usage dropped  a usage record is handed to the production Kafka publisher pointed at a broker
                 that does not exist → real publish failure → vcos_usage_records_dropped_total
  local call     one real Ollama call (free) through the guard + gateway → token metrics
  keycloak admin (--with-console) the IAM Keycloak admin client with a WRONG secret against the real
                 Keycloak → real 401s → vcos_keycloak_admin_calls_total{outcome="error"}
  policy read    (--with-console) a tenant AI-policy read as svc_approval, which has no grant on
                 tenant_settings → real permission error → fail closed + metric
  retention      (--with-console) the production retention loop run as svc_approval, which has no
                 grant on retention_schedules → real permission error → vcos_retention_runs_total{error}
  memo export    (--with-memo) the production memo PDF renderer with a corrupt font file installed
                 → real ReportLab font error → vcos_memo_exports_total{outcome="error"}
  memo decision  (--with-memo) the production memo decision consumer as svc_memo on the test Postgres:
                 a decision naming a version that was not submitted → ignored, version_mismatch
  antivirus      (--with-antivirus) the production ClamAV client: the EICAR test file against the real
                 test clamd (VCOS_TEST_CLAMAV) → infected; a closed port → real scan-unavailable errors
  billing        (--with-billing) the production IAM Stripe webhook route with deliveries signed by the
                 wrong secret → real signature-verification failures (F06)

All texts are synthetic; no tenant data is used.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KAFKA_BOOTSTRAP_SERVERS", "no-such-broker.invalid:9092")   # real failure on publish

from prometheus_client import start_http_server  # noqa: E402

from shared.llm import usage  # noqa: E402
from shared.llm.gateway import GatewayDenied, ModelGateway  # noqa: E402
from shared.llm.guard import GuardContext, GuardedLLM  # noqa: E402

PURPOSE = "observability.gateway_check"
TENANT = "alert-check-tenant"


def emit() -> dict:
    done = {}
    guard = GuardedLLM(ModelGateway()).bind(GuardContext(tenant_id=TENANT, purpose=PURPOSE, user_sub="alert-check",
                                                        roles=("analyst",)))
    try:
        guard.complete("extraction_precise", "Name the company.",
                       untrusted=[guard.untrusted("Acme Robotics. Contact: founder@acme.example")])
        done["quality_floor"] = "NOT DENIED"
    except GatewayDenied as exc:
        done["quality_floor"] = exc.reason
    if "--with-ollama" in sys.argv:
        out = guard.complete("summarize_short", "Summarise in five words.",
                             untrusted=[guard.untrusted("Acme Robotics builds warehouse robots.")], max_tokens=30)
        done["local_call"] = "ok" if out.text.strip() else "empty"
    usage.record_tool(tenant_id=TENANT, purpose=PURPOSE, tool_key="tavily:search")   # accounting only, no search
    done["usage_flushed"] = usage.flush(60)
    if "--with-console" in sys.argv:
        done.update(asyncio.run(_console()))
    if "--with-memo" in sys.argv:
        done.update(asyncio.run(_memo()))
    if "--with-antivirus" in sys.argv:
        done.update(asyncio.run(_antivirus()))
    if "--with-billing" in sys.argv:
        done.update(asyncio.run(_billing()))
    return done


async def _billing() -> dict:
    """The production IAM webhook route with three deliveries signed with the WRONG secret → real Stripe
    signature-verification failures (no database or Stripe account involved)."""
    import hashlib
    import hmac
    import json as _json

    import httpx

    _use_service("iam")
    os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_alert_check_only"
    from app.main import create_app  # noqa: E402

    payload = _json.dumps({"id": "evt_alert_check", "type": "checkout.session.completed", "data": {"object": {}}}).encode()
    ts = int(time.time())
    sig = hmac.new(b"whsec_not_the_configured_one", f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    codes = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://iam") as c:
        for _ in range(3):
            r = await c.post("/v1/billing/webhook", content=payload, headers={"stripe-signature": f"t={ts},v1={sig}"})
            codes.append(r.status_code)
    return {"billing_webhooks_rejected": codes}


async def _antivirus() -> dict:
    """The production ClamAV client: the EICAR test file against the REAL test clamd (→ infected), and
    the same client pointed at a closed port (→ real connection failure, scan unavailable)."""
    import socket

    _use_service("ingestion")
    from app.core.antivirus import ClamAV, ScanUnavailable  # noqa: E402

    from shared.testing_antivirus import eicar

    host, _, port = os.environ["VCOS_TEST_CLAMAV"].rpartition(":")
    found = await ClamAV(host=host, port=int(port), timeout=60).scan(eicar())
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    closed = s.getsockname()[1]
    s.close()
    errors = 0
    for _ in range(3):
        try:
            await ClamAV(host="127.0.0.1", port=closed, timeout=5).scan(b"alert check")
        except ScanUnavailable:
            errors += 1
    return {"antivirus_infected": found.signature, "antivirus_errors": errors}


def _use_service(name: str) -> None:
    """Make ``app`` resolve to services/<name>/app (each service has its own ``app`` package)."""
    for mod in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    sys.path[:] = [p for p in sys.path if not p.startswith(str(ROOT / "services"))]
    sys.path.insert(0, str(ROOT / "services" / name))


async def _memo() -> dict:
    import tempfile
    import uuid

    from sqlalchemy import text

    from shared.db.session import make_tenant_sessionmaker
    from shared.testing_tenancy import provisioned_admin, service_engine

    _use_service("memo")
    from app.consumers.approval_decided_consumer import build_approval_decided_consumer
    from app.core import export as memo_export

    out = {}
    fonts = Path(tempfile.mkdtemp())
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        (fonts / name).write_bytes(b"corrupt font for the alert check")
    os.environ["MEMO_PDF_FONT_DIR"] = str(fonts)
    view = memo_export.ExportView(memo_id="alert-check", title="Synthetic memo", tenant_id=TENANT, version=1,
                                  status_line="DRAFT", sections={"s": {"content": "Synthetic.", "citations": []}})
    try:
        memo_export.render(view, "pdf")
        out["memo_export"] = "NOT FAILED"
    except memo_export.ExportFailed as exc:
        out["memo_export"] = f"failed as expected ({exc})"
    admin = await provisioned_admin()
    engine = service_engine("memo")
    memo_id = uuid.uuid4()
    try:
        async with admin.begin() as conn:
            await conn.execute(text(
                "INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, "
                "current_version, submitted_version) VALUES (:id, :t, :s, 'Synthetic memo', 'pending_approval', "
                "CAST('{}' AS json), 'alert-check', 2, 2)"), {"id": memo_id, "t": TENANT, "s": uuid.uuid4()})
        consumer = build_approval_decided_consumer(session_factory=make_tenant_sessionmaker(engine),
                                                   publisher=lambda *a, **k: None, notify=lambda *a, **k: None)
        result = await consumer.process({
            "tenant_id": TENANT, "review_item_id": str(uuid.uuid4()), "entity_type": "memo",
            "entity_id": str(memo_id), "action_type": "publish_memo", "decision": "approved",
            "decided_by": "alert-check", "entity_version": 1})
        async with admin.connect() as conn:
            status = (await conn.execute(text("SELECT status FROM memos WHERE id = :id"), {"id": memo_id})).scalar()
        out["memo_decision"] = f"{result}, memo still {status}"
    finally:
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM memos WHERE id = :id"), {"id": memo_id})
        await engine.dispose()
        await admin.dispose()
    return out


async def _console() -> dict:
    sys.path.insert(0, str(ROOT / "services" / "iam"))
    from app.core.keycloak_admin import KeycloakAdmin, KeycloakAdminError  # noqa: E402

    from shared.db.session import make_tenant_sessionmaker, tenant_session
    from shared.tenancy.ai_policy import ai_policy_for
    from shared.testing_tenancy import provisioned_admin, service_engine

    out = {}
    kc = KeycloakAdmin(base_url=os.environ["VCOS_TEST_KEYCLOAK"], realm="vc-os", client_secret="wrong-secret-for-alert-check")
    failures = 0
    for _ in range(3):
        try:
            await kc.list_users("alert-check-tenant")
        except KeycloakAdminError:
            failures += 1
    await kc.close()
    out["keycloak_admin_failures"] = failures
    admin = await provisioned_admin()                    # test roles/passwords exist (idempotent)
    await admin.dispose()
    engine = service_engine("approval")                  # no grant on tenant_settings
    async with tenant_session(TENANT, make_tenant_sessionmaker(engine)) as db:
        out["policy_on_error"] = await ai_policy_for(TENANT, db)
    # retention: the ingestion job's own loop, on a role without access to the schedule
    sys.path.insert(0, str(ROOT / "services" / "ingestion"))
    for name in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        del sys.modules[name]                              # the iam "app" package was imported above
    sys.path.remove(str(ROOT / "services" / "iam"))
    from app.core.retention import RetentionJob, run_forever  # noqa: E402

    os.environ["RETENTION_INTERVAL_SECONDS"] = "1"
    stop = asyncio.Event()
    task = asyncio.create_task(run_forever(RetentionJob(sessions=make_tenant_sessionmaker(engine)), stop))
    await asyncio.sleep(2)
    stop.set()
    await task
    out["retention_run"] = "failed as expected"
    await engine.dispose()
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve-seconds", type=int, default=0)
    parser.add_argument("--with-ollama", action="store_true")
    parser.add_argument("--with-console", action="store_true")
    parser.add_argument("--with-memo", action="store_true")
    parser.add_argument("--with-antivirus", action="store_true")
    parser.add_argument("--with-billing", action="store_true")
    args = parser.parse_args()
    start_http_server(8000)
    print("metrics on :8000", flush=True)
    print("events", emit(), flush=True)
    time.sleep(args.serve_seconds)
