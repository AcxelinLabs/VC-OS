"""F01-T11 / TC-SEC-08 (F01-NR-13): erasing a startup-sandbox tenant removes its rows,
vectors, graph nodes, cache keys and files — and nothing of any other tenant.

Real stores: Postgres (vcos_eraser under RLS; audit as svc_iam), Qdrant, Neo4j, Redis.
S3 runs in-process (moto). Every tenant table is seeded for both tenants with real
foreign-key links, so the deletion order is exercised with constraints enforced.
Decoys whose keys share a prefix with the target (``<target>:x``, ``<target>x``) prove that
prefix matching cannot over-delete.

Needs VCOS_TEST_DATABASE_URL, VCOS_TEST_QDRANT (host:port), VCOS_TEST_NEO4J (bolt URI),
VCOS_TEST_NEO4J_PASSWORD, VCOS_TEST_REDIS (redis URL). Skipped otherwise.
"""

import hashlib
import os
import uuid
from unittest.mock import MagicMock

import boto3
import httpx
import pytest
import pytest_asyncio
from moto import mock_aws
from sqlalchemy import text

from shared.db.roles import table_owner_map
from shared.db.session import make_tenant_sessionmaker
from shared.events.schemas import TenantErasedEvent
from shared.testing_tenancy import (
    DB_URL,
    bind_app,
    eraser_engine,
    provisioned_admin,
    seed_every_tenant_table,
    service_engine,
)

QDRANT = os.environ.get("VCOS_TEST_QDRANT")
NEO4J = os.environ.get("VCOS_TEST_NEO4J")
NEO4J_PW = os.environ.get("VCOS_TEST_NEO4J_PASSWORD", "")
REDIS = os.environ.get("VCOS_TEST_REDIS")
pytestmark = pytest.mark.skipif(not all([DB_URL, QDRANT, NEO4J, REDIS]), reason="erasure test stores not configured")

PLATFORM = "vcos-platform"
BUCKET = "vc-os-erasure-test"
TABLES = sorted(table_owner_map())


def _sha(n: int) -> str:
    return hashlib.sha256(str(n).encode()).hexdigest()


@pytest_asyncio.fixture
async def world(monkeypatch):
    from neo4j import AsyncGraphDatabase
    from qdrant_client import AsyncQdrantClient
    from qdrant_client.models import Distance, PointStruct, VectorParams
    import redis.asyncio as aioredis

    suffix = uuid.uuid4().hex[:8]
    target, keeper = f"startup-sandbox:{suffix}", f"vc-{suffix}"
    decoys = [f"{target}:x", f"{target}x"]  # prefix look-alikes that must survive
    tenants = [target, keeper, *decoys]

    admin = await provisioned_admin()
    async with admin.begin() as conn:
        for tenant in (target, keeper):
            await seed_every_tenant_table(conn, tenant)

    host, port = QDRANT.split(":")
    qdrant = AsyncQdrantClient(host=host, port=int(port))
    collection = f"erasure_test_{suffix}"
    await qdrant.create_collection(collection, vectors_config=VectorParams(size=4, distance=Distance.COSINE))
    await qdrant.upsert(collection, wait=True, points=[
        PointStruct(id=str(uuid.uuid4()), vector=[0.1, 0.2, 0.3, 0.4], payload={"tenant_id": t})
        for t in tenants for _ in range(2)])

    neo4j = AsyncGraphDatabase.driver(NEO4J, auth=("neo4j", NEO4J_PW))
    async with neo4j.session() as s:
        for t in tenants:
            await s.run("CREATE (:Entity {tenant_id: $t, canonical_id: $a})-[:REL]->(:Entity {tenant_id: $t, canonical_id: $b})",
                        t=t, a=str(uuid.uuid4()), b=str(uuid.uuid4()))

    redis = aioredis.from_url(REDIS, decode_responses=False)
    for i, t in enumerate(tenants):
        for j in range(2):
            await redis.set(f"t:{t}:emb:{_sha(i * 10 + j)}", b"[0.1]")

    mock = mock_aws()
    mock.start()
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=BUCKET)
    for t in tenants:
        for j in range(2):
            s3.put_object(Bucket=BUCKET, Key=f"tenants/{t}/raw/{uuid.uuid4()}/f{j}.pdf", Body=b"x")

    publisher = MagicMock()
    eraser_eng = eraser_engine(pool_size=2)
    iam_eng = service_engine("iam")

    from app.core.erasure import TenantEraser

    def make_eraser(**override):
        options = dict(pg_sessionmaker=make_tenant_sessionmaker(eraser_eng), qdrant_client=qdrant,
                       qdrant_collection=collection, neo4j_driver=neo4j, redis_client=redis,
                       s3_client=s3, s3_bucket=BUCKET, publish=publisher)
        options.update(override)
        return TenantEraser(**options)

    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    ctx = dict(admin=admin, target=target, keeper=keeper, decoys=decoys, qdrant=qdrant, collection=collection,
               neo4j=neo4j, redis=redis, s3=s3, publisher=publisher, make_eraser=make_eraser, iam_eng=iam_eng)
    try:
        yield ctx
    finally:
        mock.stop()
        await qdrant.delete_collection(collection)
        await qdrant.close()
        async with neo4j.session() as s:
            await s.run("MATCH (n) WHERE n.tenant_id IN $ts DETACH DELETE n", ts=tenants)
        await neo4j.close()
        for t in tenants:
            async for k in redis.scan_iter(match=f"t:{t}:emb:*"):
                await redis.delete(k)
        await redis.aclose()
        await eraser_eng.dispose()
        await iam_eng.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("SET LOCAL session_replication_role = replica"))
            for table in TABLES:
                await conn.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = ANY(:t)'),
                                   {"t": [target, keeper, PLATFORM]})
        await admin.dispose()


async def _state(ctx, tenant) -> dict:
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    async with ctx["admin"].connect() as conn:
        rows = {t: (await conn.execute(text(f'SELECT count(*) FROM "{t}" WHERE tenant_id = :x'), {"x": tenant})).scalar()
                for t in TABLES}
    flt = Filter(must=[FieldCondition(key="tenant_id", match=MatchValue(value=tenant))])
    vectors = (await ctx["qdrant"].count(ctx["collection"], count_filter=flt, exact=True)).count
    async with ctx["neo4j"].session() as s:
        nodes = (await (await s.run("MATCH (n {tenant_id: $t}) RETURN count(n) AS c", t=tenant)).single())["c"]
    keys = len([k async for k in ctx["redis"].scan_iter(match=f"t:{tenant}:emb:*")
                if k.decode().count(":") == tenant.count(":") + 3])
    files = ctx["s3"].list_objects_v2(Bucket=BUCKET, Prefix=f"tenants/{tenant}/").get("KeyCount", 0)
    return {"rows": sum(rows.values()), "tables_with_rows": sum(1 for v in rows.values() if v),
            "vectors": vectors, "nodes": nodes, "keys": keys, "files": files}


async def _call(ctx, eraser, *, user_tenant=PLATFORM, roles=("platform_operator",), target=None, confirm=None,
                dry_run=False):
    from app.core.erasure_wiring import get_eraser
    from app.main import create_app
    from shared.auth.middleware import get_current_user
    from shared.testing_tenancy import user_for

    app = create_app()
    bind_app(app, ctx["iam_eng"])
    app.dependency_overrides[get_current_user] = lambda: user_for(user_tenant, list(roles))
    app.dependency_overrides[get_eraser] = lambda: eraser
    target = target or ctx["target"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.post(f"/v1/admin/tenants/{target}/erasure",
                            json={"confirm_tenant_id": confirm or target, "dry_run": dry_run})


# 45 tenant tables: F04 +consent_records, startup_signup_attempts; F06 +tenant_plans, quota_reservations, billing_events
FULL = {"rows": 45, "tables_with_rows": 45, "vectors": 2, "nodes": 2, "keys": 2, "files": 2}
EMPTY = {"rows": 0, "tables_with_rows": 0, "vectors": 0, "nodes": 0, "keys": 0, "files": 0}


@pytest.mark.asyncio
async def test_dry_run_counts_everything_and_deletes_nothing(world):
    ctx = world
    r = await _call(ctx, ctx["make_eraser"](), dry_run=True)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "dry_run"
    assert sum(body["stores"]["postgres"]["count"].values()) == 45   # F04 added 2 tenant tables, F06 added 3
    assert {k: body["stores"][k]["count"] for k in ("qdrant", "neo4j", "redis", "s3")} == \
        {"qdrant": 2, "neo4j": 2, "redis": 2, "s3": 2}
    assert await _state(ctx, ctx["target"]) == FULL
    ctx["publisher"].assert_not_called()


@pytest.mark.asyncio
async def test_erasure_removes_the_tenant_everywhere_and_nothing_else(world):
    ctx = world
    r = await _call(ctx, ctx["make_eraser"]())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "completed", body
    assert await _state(ctx, ctx["target"]) == EMPTY
    assert await _state(ctx, ctx["keeper"]) == FULL                      # VC firm untouched
    for decoy in ctx["decoys"]:                                           # prefix look-alikes untouched
        state = await _state(ctx, decoy)
        assert (state["vectors"], state["nodes"], state["keys"], state["files"]) == (2, 2, 2, 2)
    topic, event = ctx["publisher"].call_args.args
    assert topic == "vc.tenant.erased" and isinstance(event, TenantErasedEvent) and event.tenant_id == ctx["target"]

    again = (await _call(ctx, ctx["make_eraser"]())).json()           # idempotent
    assert again["status"] == "completed" and again["stores"]["postgres"]["count"] == {}


@pytest.mark.asyncio
async def test_platform_records_about_the_tenant_are_erased_too(world):
    """F29: the registry entry and the platform cost mirror describe the tenant — erased with it;
    the same records about another tenant stay."""
    ctx = world
    insert = ("INSERT INTO platform_tenants (id, tenant_id, subject_tenant_id, display_name, tenant_class, plan, status, "
              "created_by) VALUES (gen_random_uuid(), :p, :s, 'n', 'vc_firm', 'standard', 'active', 'op')",
              "INSERT INTO platform_usage_records (id, tenant_id, subject_tenant_id, occurred_at, kind, hosting, model, "
              "calls, input_tokens, output_tokens, cost_usd) VALUES (gen_random_uuid(), :p, :s, now(), 'llm', 'api', "
              "'anthropic:claude-haiku-5-5', 1, 1, 1, 0.01)")
    async with ctx["admin"].begin() as conn:
        for subject in (ctx["target"], ctx["keeper"]):
            for sql in insert:
                await conn.execute(text(sql), {"p": PLATFORM, "s": subject})

    dry = (await _call(ctx, ctx["make_eraser"](), dry_run=True)).json()
    assert dry["stores"]["postgres"]["count"]["platform_tenants:platform_record"] == 1
    assert (await _call(ctx, ctx["make_eraser"]())).json()["status"] == "completed"
    async with ctx["admin"].connect() as conn:
        left = {s: [(await conn.execute(text(f'SELECT count(*) FROM "{t}" WHERE tenant_id = :p AND subject_tenant_id = :s'),
                                        {"p": PLATFORM, "s": s})).scalar() for t in ("platform_tenants", "platform_usage_records")]
                for s in (ctx["target"], ctx["keeper"])}
    assert left == {ctx["target"]: [0, 0], ctx["keeper"]: [1, 1]}


@pytest.mark.asyncio
async def test_audit_is_content_free_and_in_the_platform_tenant(world):
    ctx = world
    await _call(ctx, ctx["make_eraser"]())
    async with ctx["admin"].connect() as conn:
        rows = (await conn.execute(text(
            "SELECT tenant_id, action, resource_id, metadata_json::text AS meta FROM iam_audit_log "
            "WHERE resource_type = 'tenant' AND resource_id = :ref ORDER BY created_at"),
            {"ref": hashlib.sha256(ctx["target"].encode()).hexdigest()[:16]})).all()
    assert [(r.tenant_id, r.action) for r in rows] == [
        (PLATFORM, "tenant.erasure.requested"), (PLATFORM, "tenant.erasure.completed")]
    assert all(ctx["target"] not in (r.meta or "") for r in rows)


@pytest.mark.asyncio
@pytest.mark.parametrize("user_tenant, roles, expected", [
    (PLATFORM, ("admin",), 403),                       # not an operator
    ("vc-other", ("platform_operator",), 403),         # operator role in the wrong tenant
])
async def test_only_platform_operators_may_erase(world, user_tenant, roles, expected):
    ctx = world
    r = await _call(ctx, ctx["make_eraser"](), user_tenant=user_tenant, roles=roles)
    assert (r.status_code, r.json()) == (expected, {"detail": "Forbidden"})
    assert await _state(ctx, ctx["target"]) == FULL


@pytest.mark.asyncio
@pytest.mark.parametrize("target, confirm", [
    (None, "something-else"),        # confirmation mismatch
    (PLATFORM, None),                # platform tenant protected
    ("bad%20tenant", "bad tenant"),  # invalid id
])
async def test_unsafe_requests_are_refused(world, target, confirm):
    ctx = world
    r = await _call(ctx, ctx["make_eraser"](), target=target, confirm=confirm)
    assert r.status_code == 400
    assert await _state(ctx, ctx["target"]) == FULL


@pytest.mark.asyncio
async def test_unconfigured_store_makes_the_erasure_incomplete(world):
    ctx = world
    body = (await _call(ctx, ctx["make_eraser"](neo4j_driver=None))).json()
    assert body["status"] == "incomplete"
    assert body["stores"]["neo4j"] == {"state": "not_configured"}
    assert (await _state(ctx, ctx["target"]))["nodes"] == 2


@pytest.mark.asyncio
async def test_store_failure_leaves_postgres_intact_for_a_retry(world):
    ctx = world
    broken = MagicMock()
    broken.collection_exists.side_effect = ConnectionError("qdrant down")
    body = (await _call(ctx, ctx["make_eraser"](qdrant_client=broken))).json()
    assert body["status"] == "failed"
    assert body["stores"]["qdrant"] == {"state": "failed", "error_type": "ConnectionError"}
    assert body["stores"]["postgres"]["state"] == "skipped"
    assert (await _state(ctx, ctx["target"]))["rows"] == 45
    ctx["publisher"].assert_not_called()
