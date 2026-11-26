"""Build the TenantEraser from environment (specs F01-T11).

A store is configured only when its settings are present; otherwise the erasure report
says ``not_configured`` for it and the overall status cannot be ``completed``.

  ERASURE_DATABASE_URL   vcos_eraser role (required for Postgres erasure)
  QDRANT_HOST / QDRANT_PORT / QDRANT_COLLECTION
  NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD
  REDIS_URL
  S3_BUCKET_NAME (+ AWS_* / AWS_ENDPOINT_URL as for ingestion)
  KAFKA_BOOTSTRAP_SERVERS (tenant-erased event)
"""

from __future__ import annotations

import os

from shared.db.role_check import assert_unprivileged_db_role
from shared.db.session import make_tenant_sessionmaker

from app.core.erasure import TenantEraser

_eraser: TenantEraser | None = None


async def build_eraser_from_env() -> TenantEraser:
    pg = None
    if url := os.getenv("ERASURE_DATABASE_URL"):
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url, hide_parameters=True, pool_size=2)
        await assert_unprivileged_db_role(engine)  # the eraser must not bypass RLS either
        pg = make_tenant_sessionmaker(engine)

    qdrant = None
    if host := os.getenv("QDRANT_HOST"):
        from qdrant_client import AsyncQdrantClient

        qdrant = AsyncQdrantClient(host=host, port=int(os.getenv("QDRANT_PORT", "6333")))

    neo4j = None
    if uri := os.getenv("NEO4J_URI"):
        from neo4j import AsyncGraphDatabase

        neo4j = AsyncGraphDatabase.driver(uri, auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "")))

    redis = None
    if redis_url := os.getenv("REDIS_URL"):
        import redis.asyncio as aioredis

        redis = aioredis.from_url(redis_url, decode_responses=False)

    s3, bucket = None, os.getenv("S3_BUCKET_NAME")
    if bucket:
        import boto3

        kwargs = {"region_name": os.getenv("AWS_REGION", "us-east-1")}
        if endpoint := os.getenv("AWS_ENDPOINT_URL"):
            kwargs["endpoint_url"] = endpoint
        s3 = boto3.client("s3", **kwargs)

    publish = None
    if os.getenv("KAFKA_BOOTSTRAP_SERVERS"):
        from shared.events.producer import kafka_producer

        publish = kafka_producer.publish

    return TenantEraser(pg_sessionmaker=pg, qdrant_client=qdrant,
                        qdrant_collection=os.getenv("QDRANT_COLLECTION", "vc_documents"),
                        neo4j_driver=neo4j, redis_client=redis, s3_client=s3, s3_bucket=bucket,
                        publish=publish)


async def get_eraser() -> TenantEraser:
    """FastAPI dependency (overridden in tests)."""
    global _eraser
    if _eraser is None:
        _eraser = await build_eraser_from_env()
    return _eraser
