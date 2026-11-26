"""F05 founder improvement memo on the real memo path: POST /v1/improvement-memos as svc_memo on
Postgres (RLS), the REAL guard and model gateway (routing policy + catalog) and the REAL local Ollama.

The founder workspace's AI setting is "self-hosted only", so no paid API can be called: the gateway
either refuses (llama3.2 measured below the improvement_memo floor → QUALITY_FLOOR_UNMET_SELF_HOSTED)
or generates with llama3.2 — the test follows the catalog's measurement, it does not assume a result.
The RAG sibling is a recorder (it proves the route asks ONLY RAG, with the founder's own token); the
full path through real RAG/Keycloak is the Playwright founder test.

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, OLLAMA_BASE_URL (test Ollama).
"""

import socket
import uuid

import httpx
import pytest
import pytest_asyncio
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from shared.auth.middleware import CurrentUser, get_current_user
from shared.llm.catalog import load_catalog
from shared.llm.policy import load_policy
from shared.observability.metrics import IMPROVEMENT_MEMOS_TOTAL
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

CHUNKS = [
    {"text": "Helios Grid - software that lets small solar installers bid on grid-balancing contracts.",
     "citation": {"chunk_id": "c1", "document_id": "d1", "source_ref": "deck.pdf", "page_number": 1}},
    {"text": "Traction: 14 paying installers, $310K ARR, 9% monthly growth since March.",
     "citation": {"chunk_id": "c3", "document_id": "d1", "source_ref": "deck.pdf", "page_number": 3}},
    {"text": "Ask: $2M seed for 18 months of runway. Use of funds not broken down.",
     "citation": {"chunk_id": "c5", "document_id": "d1", "source_ref": "deck.pdf", "page_number": 5}},
]


EXHAUSTED = "You have used 3 of 3 feedback reviews in the last 30 days. Upgrade your plan on the Plan page for more."


def _siblings(seen, chunks, quota_status=201):
    """RAG and the IAM quota API as recorders (the real quota logic is tested in services/iam test_quota_db.py)."""
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.headers.get("authorization")))
        path = request.url.path
        if path == "/v1/retrieve":
            return httpx.Response(200, json={"query": "q", "chunks": chunks, "total_retrieved": len(chunks),
                                             "retrieval_time_ms": 1.0})
        if path == "/v1/quota/reserve":
            if quota_status == 201:
                return httpx.Response(201, json={"reservation_id": "r1", "quota": {}})
            return httpx.Response(quota_status, json={"detail": EXHAUSTED})
        if path in ("/v1/quota/r1/commit", "/v1/quota/r1/release"):
            return httpx.Response(200, json={"reservation_id": "r1", "status": path.rsplit("/", 1)[1]})
        return httpx.Response(404)
    return handler


@pytest_asyncio.fixture
async def world(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "OLLAMA_BASE_URL")
    admin = await provisioned_admin()
    engine = service_engine("memo")
    startup, vc = f"startup-sandbox:{uuid.uuid4().hex}", f"vc-{uuid.uuid4().hex[:8]}"
    async with admin.begin() as conn:            # the founder chose "self-hosted models only" (no paid API)
        await conn.execute(text("INSERT INTO tenant_settings (id, tenant_id, ai_policy, web_research_enabled, version, "
                                "updated_by) VALUES (gen_random_uuid(), :t, 'self_hosted_only', false, 1, 'test')"),
                           {"t": startup})
    try:
        yield dict(admin=admin, engine=engine, startup=startup, vc=vc)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            for table in ("memo_versions", "memos", "tenant_settings"):
                await conn.execute(text(f"DELETE FROM {table} WHERE tenant_id IN (:a, :b)"), {"a": startup, "b": vc})
        await admin.dispose()


async def _post(world, tenant, roles, seen, chunks=CHUNKS, monkeypatch=None, quota_status=201, quota_down=False):
    import app.api.improvement as improvement
    from app.core.quota_client import QuotaClient
    from app.main import create_app

    app = create_app()
    bind_app(app, world["engine"])

    async def _user(request: Request) -> CurrentUser:
        return CurrentUser(sub="founder-1", tenant_id=tenant, email="f@example.com", roles=roles, name="f")

    app.dependency_overrides[get_current_user] = _user
    transport = httpx.MockTransport(_siblings(seen, chunks, quota_status))
    real_request = improvement._request

    async def _recorded(method, url, headers, label, json_body=None, http=None):
        async with httpx.AsyncClient(transport=transport) as client:
            return await real_request(method, url, headers, label, json_body, client)

    monkeypatch.setattr(improvement, "_request", _recorded)
    if quota_down:                                   # nothing listens there: a real connection failure
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        monkeypatch.setattr(improvement, "quota_client", QuotaClient(base_url=f"http://127.0.0.1:{port}"))
    else:
        monkeypatch.setattr(improvement, "quota_client",
                            QuotaClient(http=httpx.AsyncClient(transport=transport), base_url="http://iam"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=600) as c:
        return await c.post("/v1/improvement-memos", headers={"x-test-tenant": tenant, "Authorization": "Bearer founder-token-7"})


def _llama_meets_floor() -> bool:
    """Mirrors the gateway (shared/llm/policy.py select_chain): unmeasured → provisional (allowed);
    measured → allowed only at or above the floor."""
    measured = load_catalog().get("ollama:llama3.2").quality.get("improvement_memo")
    return measured is None or measured.score >= load_policy().quality_floors["improvement_memo"]


@pytest.mark.asyncio
async def test_a_vc_firm_cannot_ask_for_founder_feedback(world, monkeypatch):
    seen = []
    r = await _post(world, world["vc"], ["admin"], seen, monkeypatch=monkeypatch)
    assert r.status_code == 403 and "startup workspaces" in r.json()["detail"]
    assert seen == []                                                       # nothing was read


@pytest.mark.asyncio
async def test_only_the_founders_own_documents_are_read_and_the_gateway_decides(world, monkeypatch):
    seen = []
    before = {o: IMPROVEMENT_MEMOS_TOTAL.labels(outcome=o)._value.get() for o in ("generated", "refused_policy")}
    r = await _post(world, world["startup"], ["admin"], seen, monkeypatch=monkeypatch)
    # ONLY RAG and the quota API, with the founder's own token — no screening, financial, market or any VC
    # service (F05-R-02); the review is reserved before any model is asked and released unless a memo is stored
    generated = _llama_meets_floor()
    token = "Bearer founder-token-7"
    assert seen == [("POST", "/v1/retrieve", token), ("POST", "/v1/quota/reserve", token),
                    ("POST", f"/v1/quota/r1/{'commit' if generated else 'release'}", token)]
    async with world["admin"].connect() as conn:
        rows = (await conn.execute(text("SELECT kind, sections_json::text FROM memos WHERE tenant_id = :t"),
                                   {"t": world["startup"]})).all()
    if not generated:
        # real refusal: personal-data-safe routing allows only self-hosted models, none meets the floor
        assert r.status_code == 403, r.text
        assert "self-hosted models" in r.json()["detail"] and "Nothing was sent to any model" in r.json()["detail"]
        assert rows == []
        assert IMPROVEMENT_MEMOS_TOTAL.labels(outcome="refused_policy")._value.get() == before["refused_policy"] + 1
        return
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "improvement" and rows[0].kind == "improvement"
    sections = body["sections"]
    assert list(sections) == ["strengths", "weaknesses", "slide_suggestions", "comparables", "next_steps", "disclaimer"]
    assert "No companies are named" in sections["comparables"]["content"]
    assert "not an investment decision" in sections["disclaimer"]["content"]
    for c in sections["slide_suggestions"]["citations"]:
        assert c["page_number"] in (1, 3, 5) and c["source_chunk_id"] in ("c1", "c3", "c5")
    assert IMPROVEMENT_MEMOS_TOTAL.labels(outcome="generated")._value.get() == before["generated"] + 1


@pytest.mark.asyncio
async def test_without_documents_nothing_is_generated_or_charged(world, monkeypatch):
    seen = []
    r = await _post(world, world["startup"], ["admin"], seen, chunks=[], monkeypatch=monkeypatch)
    assert r.status_code == 409 and "Upload your pitch deck" in r.json()["detail"]
    assert [p for _, p, _ in seen] == ["/v1/retrieve"]                    # no reservation taken


@pytest.mark.asyncio
async def test_an_exhausted_quota_refuses_before_any_model_is_asked(world, monkeypatch):
    """F06-NR-03 / F05-NR-07: 402 with the quota service's message; no model call, nothing stored."""
    seen = []
    r = await _post(world, world["startup"], ["admin"], seen, monkeypatch=monkeypatch, quota_status=402)
    assert r.status_code == 402 and r.json()["detail"] == EXHAUSTED
    assert [p for _, p, _ in seen] == ["/v1/retrieve", "/v1/quota/reserve"]
    async with world["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM memos WHERE tenant_id = :t"),
                                   {"t": world["startup"]})).scalar() == 0


@pytest.mark.asyncio
async def test_an_unreachable_quota_service_refuses(world, monkeypatch):
    """F06-R-04: an unchecked quota never means free — a real connection failure (closed port)."""
    seen = []
    r = await _post(world, world["startup"], ["admin"], seen, monkeypatch=monkeypatch, quota_down=True)
    assert r.status_code == 503 and "could not be checked" in r.json()["detail"]
    async with world["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM memos WHERE tenant_id = :t"),
                                   {"t": world["startup"]})).scalar() == 0


@pytest.mark.asyncio
async def test_a_member_who_is_not_admin_cannot_generate(world, monkeypatch):
    seen = []
    r = await _post(world, world["startup"], ["viewer"], seen, monkeypatch=monkeypatch)
    assert r.status_code == 403 and seen == []


@pytest.mark.asyncio
async def test_the_database_keeps_founder_and_vc_memos_apart(world):
    insert = ("INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version, "
              "review_required, guard_flags_json, context_status_json, kind) VALUES (gen_random_uuid(), :t, gen_random_uuid(), "
              "'x', 'draft', '{}'::json, 'test', 1, false, '[]'::json, '{}'::json, :k)")
    for tenant, kind in ((world["vc"], "improvement"), (world["startup"], "investment")):
        with pytest.raises(IntegrityError, match="ck_memos_kind_tenant"):
            async with world["admin"].begin() as conn:
                await conn.execute(text(insert), {"t": tenant, "k": kind})
    async with world["admin"].begin() as conn:                          # the right pairs are accepted
        await conn.execute(text(insert), {"t": world["startup"], "k": "improvement"})
        await conn.execute(text(insert), {"t": world["vc"], "k": "investment"})
