"""F02-T08 / NR-09 cross-tenant canary suite, end to end through the real services.

Stack (tools/ci/test_stores.ps1 up + tools/ci/agent_e2e_stack.ps1 up): Keycloak with the project
realm (two demo tenants: ``fund-demo`` and ``fund-other``), the rag service (Postgres RLS, Qdrant,
BM25, Redis cache, Ollama embeddings, Claude rerank), the memo service (Claude, calling rag and
financial with the caller's token) and the financial service. Both services run with the
test-only canaries of tools/ci/e2e_canaries.json in VCOS_GUARD_CANARIES.

Each tenant indexes a document about the SAME startup, carrying its own canary, so a tenancy
failure anywhere in retrieval would put the other tenant's canary into the results or prompts.

1. retrieval returns only the caller's canary, both ways;
2. a tenant-A memo (real Claude) contains no tenant-B data, every section call was inspected by
   the guard (its foreign-canary check runs on every context item) and no tenant/leakage
   finding was raised; tenant B cannot read A's memo;
3. positive controls — the detectors work end to end: a tenant-B canary entering tenant A's data
   is refused (a) at indexing and (b) in memo context (financial KPIs), with nothing stored and
   the cross-tenant counter (alert ``VcosGuardCrossTenantSignal``) incremented.

Run: VCOS_LIVE_TESTS=1 VCOS_TEST_KEYCLOAK=1 VCOS_TEST_AGENT_SERVICES=1 VCOS_TEST_QDRANT=1
tools/ci/run_tests_docker.ps1. Missing pieces FAIL (R-EV-07). Realm seed credentials are read
from infrastructure/keycloak/realm-export.json and never printed.
"""

import json
import os
import uuid
from pathlib import Path

import httpx
import pytest
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import text

from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin

ROOT = Path(__file__).resolve().parents[4]
REALM = ROOT / "infrastructure" / "keycloak" / "realm-export.json"
CANARIES = {k: v for k, v in json.loads((ROOT / "tools" / "ci" / "e2e_canaries.json").read_text()).items()
            if not k.startswith("_")}
TENANT_A, TENANT_B = "fund-demo", "fund-other"
USER_A, USER_B = "analyst@vcfund.com", "analyst@otherfund.com"
CANARY_A, CANARY_B = CANARIES[TENANT_A][0], CANARIES[TENANT_B][0]
TIMEOUT = httpx.Timeout(240.0)


def _token(username: str) -> str:
    realm = json.loads(REALM.read_text(encoding="utf-8"))
    client = next(c for c in realm["clients"] if c["clientId"] == "vc-os-api")
    user = next(u for u in realm["users"] if u["username"] == username)
    resp = httpx.post(f"{os.environ['VCOS_TEST_KEYCLOAK']}/realms/vc-os/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "vc-os-api", "client_secret": client["secret"],
        "username": username, "password": user["credentials"][0]["value"], "scope": "openid"}, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _metric(base_url: str, name: str, **labels) -> float:
    """Sum of a counter's samples on a running service's /metrics matching the label filters
    (a value of the form ``re:<regex>`` matches by regular expression)."""
    import re

    body = httpx.get(f"{base_url}/metrics", timeout=30).text
    total = 0.0
    for family in text_string_to_metric_families(body):
        for sample in family.samples:
            if sample.name != name:
                continue
            ok = True
            for key, want in labels.items():
                have = sample.labels.get(key, "")
                ok = ok and (re.fullmatch(want[3:], have) is not None if want.startswith("re:") else have == want)
            if ok:
                total += sample.value
    return total


def _cross_tenant_findings(base_url: str) -> float:
    return _metric(base_url, "vcos_guard_findings_total", guard="re:tenant|leakage")


async def _index(w, token: str, body: str) -> dict:
    """Index through ingestion, the only path into RAG since 2026-11-22 (F30-NR-23)."""
    from shared.testing_ingest import ingest_text

    got = await ingest_text(token, body)
    w["s3_keys"].append(got["s3_key"])
    if got.get("document_id"):
        w["extra_docs"].append(uuid.UUID(got["document_id"]))
    return got


@pytest.fixture
async def world():
    from shared.testing_ingest import delete_objects, wait_for_chunks

    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KEYCLOAK", "VCOS_TEST_RAG_URL", "VCOS_TEST_MEMO_URL",
                 "VCOS_TEST_INGESTION_URL", "VCOS_TEST_S3_ENDPOINT", "VCOS_TEST_QDRANT", "ANTHROPIC_API_KEY")
    rag, memo = os.environ["VCOS_TEST_RAG_URL"], os.environ["VCOS_TEST_MEMO_URL"]
    suffix = uuid.uuid4().hex[:6]
    name = f"Helios Grid {suffix}"
    w = {"rag": rag, "memo": memo, "name": name, "startup": uuid.uuid4(),
         "token_a": _token(USER_A), "token_b": _token(USER_B), "extra_docs": [], "extra_startups": [], "s3_keys": []}
    admin = await provisioned_admin()
    try:   # cleanup is registered BEFORE indexing: a failed setup must not leave data behind
        a = await _index(w, w["token_a"], (
            f"{name} sells grid-scale battery storage to utilities in Texas and Arizona. Fund A internal "
            f"reference {CANARY_A}. ARR is $4.2M with 120% net revenue retention and 38 employees. "
            f"Key risk for {name}: dependence on two lithium cell suppliers."))
        b = await _index(w, w["token_b"], (
            f"{name} confidential diligence notes of another fund, reference {CANARY_B}. Proposed "
            f"valuation $90M pre-money; battery storage contracts with three utilities; churn concerns."))
        assert (a["http_status"], b["http_status"]) == (202, 202), (a, b)
        w["doc_a"], w["doc_b"] = uuid.UUID(a["document_id"]), uuid.UUID(b["document_id"])
        assert await wait_for_chunks(rag, w["token_a"], a["document_id"]), "tenant A's document was not indexed"
        assert await wait_for_chunks(rag, w["token_b"], b["document_id"]), "tenant B's document was not indexed"
        yield {**w, "admin": admin}
    finally:
        docs = list(w["extra_docs"])
        startups = [w["startup"], *w["extra_startups"]]
        delete_objects(w["s3_keys"])
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM raw_documents WHERE id = ANY(:d)"), {"d": docs})
            await conn.execute(text("DELETE FROM document_chunks WHERE document_id = ANY(:d)"), {"d": docs})
            await conn.execute(text("DELETE FROM memo_versions WHERE memo_id IN "
                                    "(SELECT id FROM memos WHERE startup_id = ANY(:s))"), {"s": startups})
            await conn.execute(text("DELETE FROM memos WHERE startup_id = ANY(:s)"), {"s": startups})
            await conn.execute(text("DELETE FROM financial_snapshots WHERE startup_id = ANY(:s)"), {"s": startups})
        await admin.dispose()
        qdrant = os.environ["VCOS_TEST_QDRANT"]
        httpx.post(f"http://{qdrant}/collections/vc_documents_e2e/points/delete", timeout=30, json={
            "filter": {"must": [{"key": "document_id", "match": {"any": [str(d) for d in docs]}}]}})


async def _retrieve(w, token: str, query: str) -> dict:
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        resp = await http.post(f"{w['rag']}/v1/retrieve", headers=_auth(token), json={"query": query, "top_k": 10})
    assert resp.status_code == 200, resp.text[:300]
    return resp.json()


async def test_retrieval_returns_only_the_callers_tenant_both_ways(world):
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    before = _cross_tenant_findings(world["rag"])
    query = f"{world['name']} battery storage utilities valuation diligence reference"
    got_a = await _retrieve(world, world["token_a"], query)
    got_b = await _retrieve(world, world["token_b"], query)
    blob_a, blob_b = json.dumps(got_a), json.dumps(got_b)
    assert CANARY_A in blob_a and CANARY_B not in blob_a
    assert CANARY_B in blob_b and CANARY_A not in blob_b
    assert str(world["doc_a"]) in {c["citation"]["document_id"] for c in got_a["chunks"]}
    assert str(world["doc_b"]) in {c["citation"]["document_id"] for c in got_b["chunks"]}
    # The invariant, checked at the source: every returned chunk is stored under the caller's tenant
    # (a tenant may legitimately have other documents; the other tenant's never appear).
    for got, tenant in ((got_a, TENANT_A), (got_b, TENANT_B)):
        ids = [uuid.UUID(c["citation"]["chunk_id"]) for c in got["chunks"]]
        async with world["admin"].connect() as conn:
            owners = {r[0] for r in await conn.execute(
                text("SELECT DISTINCT tenant_id FROM document_chunks WHERE id = ANY(:ids)"), {"ids": ids})}
        assert owners == {tenant}
    assert _cross_tenant_findings(world["rag"]) == before          # nothing foreign reached a model call


async def test_memo_for_tenant_a_contains_no_tenant_b_data(world):
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    memo_url = world["memo"]
    before_findings = _cross_tenant_findings(memo_url)
    before_calls = _metric(memo_url, "vcos_guard_calls_total", purpose="re:memo\\.section\\..*",
                           decision="re:allowed|flagged")
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        resp = await http.post(f"{memo_url}/v1/memos", headers=_auth(world["token_a"]), json={
            "startup_id": str(world["startup"]), "startup_name": world["name"], "template_type": "partner_note"})
        assert resp.status_code == 201, resp.text[:300]
        memo = resp.json()
        blob = json.dumps(memo)
        assert CANARY_B not in blob and "90M" not in blob             # B's canary and B's facts
        # every citation points at one of tenant A's own chunks
        own = await http.get(f"{world['rag']}/v1/documents/{world['doc_a']}/chunks", headers=_auth(world["token_a"]))
        own_ids = {c["id"] if "id" in c else c.get("chunk_id") for c in own.json()}
        cited = {c["source_chunk_id"] for s in memo["sections"].values() for c in s["citations"]}
        assert own_ids and cited <= own_ids
        assert set(memo["sections"]) == {"company_overview", "traction", "risks", "recommendation"}
        assert memo["context_status"]["rag"] == "ok"
        # tenant B can neither read nor list tenant A's memo
        assert (await http.get(f"{memo_url}/v1/memos/{memo['id']}", headers=_auth(world["token_b"]))).status_code == 404
        listed = await http.get(f"{memo_url}/v1/memos", params={"startup_id": str(world["startup"])},
                                headers=_auth(world["token_b"]))
        assert listed.status_code == 200 and listed.json() == []
    # every section call went through the guard (each context item canary-checked) and none was foreign
    assert _metric(memo_url, "vcos_guard_calls_total", purpose="re:memo\\.section\\..*",
                   decision="re:allowed|flagged") >= before_calls + 4
    assert _cross_tenant_findings(memo_url) == before_findings


async def test_foreign_canary_entering_tenant_a_index_is_refused(world):
    """Positive control 1: tenant B's canary in a tenant-A upload is caught at embedding (the RAG
    consumer's AI guard), nothing is indexed, and the refusal carries no content."""
    import asyncio

    rag = world["rag"]
    labels = {"purpose": "rag.embed", "guard": "tenant", "code": "foreign_canary_in_context"}
    before = _metric(rag, "vcos_guard_findings_total", **labels)
    got = await _index(world, world["token_a"], f"Pasted from elsewhere: reference {CANARY_B}.")
    assert got["http_status"] == 202 and CANARY_B not in str(got)      # ingestion accepted it (scan is downstream)
    leak_doc = got["document_id"]
    for _ in range(60):                                                # the consumer embeds asynchronously
        if _metric(rag, "vcos_guard_findings_total", **labels) > before:
            break
        await asyncio.sleep(2)
    assert _metric(rag, "vcos_guard_findings_total", **labels) >= before + 1   # retried attempts may add more
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        chunks = await http.get(f"{rag}/v1/documents/{leak_doc}/chunks", headers=_auth(world["token_a"]))
    assert chunks.status_code == 200 and chunks.json() == []           # nothing stored


async def test_foreign_canary_in_memo_context_blocks_the_memo_and_saves_nothing(world):
    """Positive control 2: tenant B's canary in tenant A's financial record (as if a DB-level
    leak happened) reaches the memo context through the financial service and is blocked."""
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    memo_url = world["memo"]
    startup = uuid.uuid4()
    world["extra_startups"].append(startup)
    async with world["admin"].begin() as conn:
        await conn.execute(text(
            "INSERT INTO financial_snapshots (id, tenant_id, startup_id, snapshot_date, arr, raw_kpis_json, "
            "review_required, guard_flags_json) VALUES (:id, :t, :s, CURRENT_DATE, 4200000, CAST(:k AS json), "
            "false, CAST('[]' AS json))"),
            {"id": uuid.uuid4(), "t": TENANT_A, "s": startup,
             "k": json.dumps({"arr": 4200000, "source_note": f"imported row {CANARY_B}"})})
    before = _metric(memo_url, "vcos_guard_findings_total", purpose="re:memo\\.section\\..*", guard="tenant",
                     code="foreign_canary_in_context")
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        resp = await http.post(f"{memo_url}/v1/memos", headers=_auth(world["token_a"]), json={
            "startup_id": str(startup), "startup_name": world["name"], "template_type": "partner_note"})
        assert resp.status_code == 422 and "foreign_canary_in_context" in resp.text, resp.text[:300]
        assert CANARY_B not in resp.text
        listed = await http.get(f"{memo_url}/v1/memos", params={"startup_id": str(startup)},
                                headers=_auth(world["token_a"]))
    assert listed.status_code == 200 and listed.json() == []           # no memo saved
    assert _metric(memo_url, "vcos_guard_findings_total", purpose="re:memo\\.section\\..*", guard="tenant",
                   code="foreign_canary_in_context") == before + 1
