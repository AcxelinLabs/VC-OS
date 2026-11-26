"""Tenant erasure across every store (specs F01-T11, F01-NR-13, TC-SEC-08).

Order: external stores first (Qdrant, Neo4j, Redis, S3), Postgres last in ONE transaction,
then a ``vc.tenant.erased`` event so services drop in-memory state (RAG BM25). If a store
fails, Postgres is left intact so the operator can re-run; every step is idempotent.

Postgres runs as ``vcos_eraser`` (SELECT + DELETE only, no BYPASSRLS) inside a session
bound to the TARGET tenant, so row-level security itself limits each DELETE to that tenant.

A store that is not configured is reported as ``not_configured`` and the overall status
is ``incomplete`` — an erasure is ``completed`` only when every store was erased.
Reports carry counts only, never content.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.auth.jwt_policy import is_valid_tenant_id
from shared.db.roles import table_owner_map
from shared.db.session import tenant_session
from shared.utils.logging import get_logger

logger = get_logger(__name__)

STORES = ("qdrant", "neo4j", "redis", "s3", "postgres", "event")

_FK_EDGES_SQL = text(
    "SELECT c.conrelid::regclass::text AS child, c.confrelid::regclass::text AS parent "
    "FROM pg_constraint c WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace"
)


def tenant_hash(tenant_id: str) -> str:
    """Stable, content-free reference for audit records."""
    return hashlib.sha256(tenant_id.encode()).hexdigest()[:16]


def deletion_order(tables: list[str], edges: list[tuple[str, str]]) -> list[str]:
    """Children before parents (FK-safe); self-references ignored; stable for ties."""
    remaining = set(tables)
    parents_of = {t: {p for c, p in edges if c == t and p != t and p in remaining} for t in tables}
    order: list[str] = []
    while remaining:
        # a table is deletable when no remaining table references it
        ready = sorted(t for t in remaining if not any(t in parents_of[o] for o in remaining if o != t))
        if not ready:
            raise RuntimeError(f"foreign-key cycle among {sorted(remaining)}")
        order.extend(ready)
        remaining -= set(ready)
    return order


@dataclass
class ErasureReport:
    erasure_id: str
    tenant_ref: str
    dry_run: bool
    status: str = "pending"  # completed | incomplete | failed | dry_run
    stores: dict[str, dict[str, Any]] = field(default_factory=dict)

    def finalise(self) -> "ErasureReport":
        states = {name: s["state"] for name, s in self.stores.items()}
        if any(s == "failed" for s in states.values()):
            self.status = "failed"
        elif self.dry_run:
            self.status = "dry_run"
        elif all(s == "erased" for s in states.values()):
            self.status = "completed"
        else:
            self.status = "incomplete"
        return self


class TenantEraser:
    def __init__(
        self,
        *,
        pg_sessionmaker: async_sessionmaker[AsyncSession] | None,
        qdrant_client: Any | None = None,
        qdrant_collection: str = "vc_documents",
        neo4j_driver: Any | None = None,
        redis_client: Any | None = None,
        s3_client: Any | None = None,
        s3_bucket: str | None = None,
        publish: Callable[[str, Any], None] | None = None,
    ) -> None:
        self.pg = pg_sessionmaker
        self.qdrant, self.collection = qdrant_client, qdrant_collection
        self.neo4j = neo4j_driver
        self.redis = redis_client
        self.s3, self.bucket = s3_client, s3_bucket
        self.publish = publish

    async def erase(self, tenant_id: str, *, dry_run: bool) -> ErasureReport:
        if not is_valid_tenant_id(tenant_id):
            raise ValueError("invalid tenant id")
        report = ErasureReport(erasure_id=str(uuid.uuid4()), tenant_ref=tenant_hash(tenant_id), dry_run=dry_run)
        steps = (("qdrant", self.qdrant, self._qdrant), ("neo4j", self.neo4j, self._neo4j),
                 ("redis", self.redis, self._redis), ("s3", self.s3, self._s3),
                 ("postgres", self.pg, self._postgres))
        for name, configured, step in steps:
            if configured is None:
                report.stores[name] = {"state": "not_configured"}
                continue
            if name == "postgres" and not dry_run and any(
                    s["state"] == "failed" for s in report.stores.values()):
                report.stores[name] = {"state": "skipped", "reason": "earlier_store_failed"}
                continue
            try:
                count = await step(tenant_id, dry_run)
                report.stores[name] = {"state": "would_erase" if dry_run else "erased", "count": count}
            except Exception as exc:  # noqa: BLE001 — record and continue with the report
                logger.error("tenant_erasure_store_failed", store=name, erasure_id=report.erasure_id,
                             error_type=type(exc).__name__)
                report.stores[name] = {"state": "failed", "error_type": type(exc).__name__}
        report.stores["event"] = await self._event(tenant_id, report)
        return report.finalise()

    # ---------------------------------------------------------------- stores
    async def _postgres(self, tenant_id: str, dry_run: bool) -> dict[str, int]:
        counts: dict[str, int] = {}
        async with tenant_session(tenant_id, self.pg) as db:
            tables = sorted(table_owner_map())
            edges = [(r.child, r.parent) for r in (await db.execute(_FK_EDGES_SQL)).all()]
            for table in deletion_order(tables, edges):
                if dry_run:
                    n = (await db.execute(text(f'SELECT count(*) FROM "{table}" WHERE tenant_id = :t'),
                                          {"t": tenant_id})).scalar_one()
                else:
                    n = (await db.execute(text(f'DELETE FROM "{table}" WHERE tenant_id = :t'),
                                          {"t": tenant_id})).rowcount
                if n:
                    counts[table] = int(n)
            if dry_run:
                await db.rollback()
        # F29: platform-owned rows ABOUT this tenant (registry entry, cost mirror) — in a session
        # bound to the platform tenant, selected by subject. Never erases the platform tenant itself.
        from shared.auth.platform import PLATFORM_SUBJECT_TABLES, platform_tenant_id

        if tenant_id != platform_tenant_id():
            async with tenant_session(platform_tenant_id(), self.pg) as db:
                for table in PLATFORM_SUBJECT_TABLES:
                    verb = "SELECT count(*) FROM" if dry_run else "DELETE FROM"
                    result = await db.execute(text(f'{verb} "{table}" WHERE subject_tenant_id = :t'), {"t": tenant_id})
                    n = result.scalar_one() if dry_run else result.rowcount
                    if n:
                        counts[f"{table}:platform_record"] = int(n)
                if dry_run:
                    await db.rollback()
        return counts

    async def _qdrant(self, tenant_id: str, dry_run: bool) -> int:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        flt = Filter(must=[FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))])
        if not await self.qdrant.collection_exists(self.collection):
            return 0
        n = (await self.qdrant.count(self.collection, count_filter=flt, exact=True)).count
        if not dry_run and n:
            await self.qdrant.delete(self.collection, points_selector=FilterSelector(filter=flt), wait=True)
        return n

    async def _neo4j(self, tenant_id: str, dry_run: bool) -> int:
        async with self.neo4j.session() as session:
            if dry_run:
                rec = await (await session.run("MATCH (n {tenant_id: $t}) RETURN count(n) AS c", t=tenant_id)).single()
                return int(rec["c"])
            total = 0
            while True:  # batched so a large tenant does not need one huge transaction
                rec = await (await session.run(
                    "MATCH (n {tenant_id: $t}) WITH n LIMIT 5000 DETACH DELETE n RETURN count(*) AS c",
                    t=tenant_id)).single()
                total += int(rec["c"])
                if rec["c"] == 0:
                    return total

    async def _redis(self, tenant_id: str, dry_run: bool) -> int:
        # Keys are exactly t:{tenant}:emb:{sha256}. Tenant ids may contain ":", so the scan
        # pattern alone could also match "t:{tenant}:x:emb:…" of tenant "{tenant}:x" — every
        # key is therefore checked against the exact format before deletion.
        exact = re.compile(rb"t:" + re.escape(tenant_id.encode()) + rb":emb:[0-9a-f]{64}")
        keys = [k async for k in self.redis.scan_iter(match=f"t:{tenant_id}:emb:*", count=500)
                if exact.fullmatch(k if isinstance(k, bytes) else k.encode())]
        if keys and not dry_run:
            for i in range(0, len(keys), 500):
                await self.redis.delete(*keys[i:i + 500])
        return len(keys)

    async def _s3(self, tenant_id: str, dry_run: bool) -> int:
        prefix = f"tenants/{tenant_id}/"  # trailing slash: "tenants/a/" never matches "tenants/a:b/"

        def _run() -> int:
            total = 0
            for page in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
                keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                total += len(keys)
                if keys and not dry_run:
                    result = self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True})
                    if result.get("Errors"):
                        raise RuntimeError(f"{len(result['Errors'])} objects not deleted")
            return total

        return await asyncio.to_thread(_run)

    async def _event(self, tenant_id: str, report: ErasureReport) -> dict[str, Any]:
        if report.dry_run:
            return {"state": "would_erase"}
        if self.publish is None:
            return {"state": "not_configured"}
        if report.stores.get("postgres", {}).get("state") != "erased":
            return {"state": "skipped", "reason": "postgres_not_erased"}
        from shared.events.schemas import TenantErasedEvent
        from shared.events.topics import KafkaTopic

        try:
            event = TenantErasedEvent(tenant_id=tenant_id, erasure_id=uuid.UUID(report.erasure_id))
            await asyncio.to_thread(self.publish, str(KafkaTopic.TENANT_ERASED), event)
            return {"state": "erased"}  # in-memory state notified
        except Exception as exc:  # noqa: BLE001
            return {"state": "failed", "error_type": type(exc).__name__}
