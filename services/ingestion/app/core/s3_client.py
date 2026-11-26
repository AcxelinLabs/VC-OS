"""S3 client wrapper: presigned URL generation + upload helpers."""
from __future__ import annotations

import os
import uuid
from typing import Optional

import boto3
from botocore.config import Config

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# If AWS_ENDPOINT_URL is set (e.g., pointing to MinIO or moto server), use it.
_ENDPOINT_URL: Optional[str] = os.environ.get("AWS_ENDPOINT_URL")
_BUCKET_NAME: str = os.environ.get("S3_BUCKET_NAME", "vc-os-ingestion")
_PRESIGN_EXPIRY: int = int(os.environ.get("S3_PRESIGN_EXPIRY_SECONDS", "3600"))
_REGION: str = os.environ.get("AWS_REGION", "us-east-1")
# Browser-reachable endpoint for PRESIGNED URLs (the browser uploads directly). The host is part of
# the signature, so URLs must be signed for the address the browser will use — e.g. the service
# reaches storage at http://minio:9000 while browsers use http://localhost:9000. Unset with AWS S3
# (its endpoint is already public). Added 2026-11-19 for the document upload UI (F02-T05/T06).
_PUBLIC_ENDPOINT_URL: Optional[str] = os.environ.get("AWS_PUBLIC_ENDPOINT_URL")


def _make_s3_client(endpoint_url: Optional[str] = None) -> "boto3.client":
    kwargs: dict = {
        "region_name": _REGION,
        "config": Config(signature_version="s3v4"),
    }
    endpoint = endpoint_url or _ENDPOINT_URL
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.client("s3", **kwargs)


def tenant_prefix(tenant_id: object) -> str:
    """Object-key prefix owned by a tenant."""
    return f"tenants/{tenant_id}/"


def safe_filename(filename: str) -> str:
    """Reduce a client-supplied filename to a single safe path segment.

    Drops any directory parts (``/`` or ``\\``) and ``..`` so a filename cannot
    add key segments outside ``tenants/{tenant}/raw/{uuid}/``.
    """
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if name in {"", ".", ".."}:
        raise ValueError("invalid filename")
    return name


def is_upload_key(s3_key: str, tenant_id: object) -> bool:
    """True for keys issued by ``generate_presigned_put`` (``tenants/{t}/raw/...``)."""
    return s3_key.startswith(f"{tenant_prefix(tenant_id)}raw/")


def document_key(tenant_id: object, filename: str) -> str:
    """Key of a stored original (F30-T14): never handed out in a presigned upload URL, so nobody can
    overwrite the file a document (and any evaluation of it) was parsed from."""
    return f"{tenant_prefix(tenant_id)}documents/{uuid.uuid4()}/{safe_filename(filename)}"


def assert_key_owned_by(s3_key: str, tenant_id: object) -> None:
    """Raise PermissionError unless s3_key lives under the tenant's prefix.

    specs F01-T14, finding 5 in specs/features/F01-tenant-isolation/design.md §6.2.
    """
    segments = s3_key.split("/")
    if not s3_key.startswith(tenant_prefix(tenant_id)) or ".." in segments or "" in segments[:-1]:
        raise PermissionError("object key does not belong to this tenant")


class S3Client:
    """Thin wrapper around boto3 S3 for presigned URL generation."""

    def __init__(self) -> None:
        self._client = _make_s3_client()
        # Signing only — no network call is made when a URL is presigned.
        self._presign_client = _make_s3_client(_PUBLIC_ENDPOINT_URL) if _PUBLIC_ENDPOINT_URL else self._client
        self._bucket = _BUCKET_NAME

    # ------------------------------------------------------------------
    # Presigned PUT (upload)
    # ------------------------------------------------------------------

    def generate_presigned_put(
        self,
        filename: str,
        content_type: str,
        tenant_id: uuid.UUID,
        expiry: int = _PRESIGN_EXPIRY,
    ) -> tuple[str, str]:
        """Return (presigned_url, s3_key)."""
        s3_key = f"{tenant_prefix(tenant_id)}raw/{uuid.uuid4()}/{safe_filename(filename)}"
        url = self._presign_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._bucket,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=expiry,
        )
        logger.debug("Generated presigned PUT: s3_key=%s", s3_key)
        return url, s3_key

    # ------------------------------------------------------------------
    # Presigned GET (download)
    # ------------------------------------------------------------------

    def generate_presigned_get(
        self,
        s3_key: str,
        expiry: int = _PRESIGN_EXPIRY,
    ) -> str:
        """Return a presigned GET URL for an existing S3 object."""
        url = self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": s3_key},
            ExpiresIn=expiry,
        )
        logger.debug("Generated presigned GET: s3_key=%s", s3_key)
        return url

    # ------------------------------------------------------------------
    # Direct download (for server-side ingestion)
    # ------------------------------------------------------------------

    def object_size(self, s3_key: str) -> int:
        """Size in bytes of an uploaded object (HEAD; no download)."""
        return int(self._client.head_object(Bucket=self._bucket, Key=s3_key)["ContentLength"])

    def download_bytes(self, s3_key: str) -> bytes:
        """Download an S3 object and return its bytes."""
        response = self._client.get_object(Bucket=self._bucket, Key=s3_key)
        return response["Body"].read()

    # ------------------------------------------------------------------
    # Upload bytes directly (used internally)
    # ------------------------------------------------------------------

    def upload_bytes(
        self,
        data: bytes,
        s3_key: str,
        content_type: str = "application/octet-stream",
    ) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=s3_key,
            Body=data,
            ContentType=content_type,
        )
        logger.debug("Uploaded %d bytes to s3_key=%s", len(data), s3_key)

    # ------------------------------------------------------------------
    # Delete (retention, F29-NR-16)
    # ------------------------------------------------------------------

    def delete_object(self, s3_key: str, tenant_id: str) -> None:
        """Delete one object of ``tenant_id``; refuses keys outside the tenant's prefix.
        Deleting a missing key succeeds (S3 semantics), so retries are safe."""
        assert_key_owned_by(s3_key, tenant_id)
        self._client.delete_object(Bucket=self._bucket, Key=s3_key)

