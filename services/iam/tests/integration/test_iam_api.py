"""Integration tests for the IAM FastAPI application.

Uses httpx.AsyncClient with the FastAPI test transport so no real server is
started.  Network calls (JWKS fetch, DB) are mocked at module boundaries.

Test matrix:
  - test_health_endpoint_returns_200
  - test_me_endpoint_requires_auth
  - test_audit_log_admin_only
  - test_permission_check_returns_bool
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from jose import jwt

# ---------------------------------------------------------------------------
# RSA key pair for test tokens
# ---------------------------------------------------------------------------

_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_KEY = _PRIVATE_KEY.public_key()

_PRIVATE_PEM = _PRIVATE_KEY.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.TraditionalOpenSSL,
    encryption_algorithm=serialization.NoEncryption(),
).decode()

_PUBLIC_PEM = _PUBLIC_KEY.public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()

_ALGORITHM = "RS256"


def _make_token(
    sub: str = "user-int-test",
    tenant_id: str = "tenant-int",
    email: str = "int@example.com",
    roles: list[str] | None = None,
    exp_offset: int = 3600,
) -> str:
    if roles is None:
        roles = ["analyst"]
    now = int(time.time())
    claims = {
        "sub": sub,
        "email": email,
        "name": "Integration Test User",
        "tenant_id": tenant_id,
        "iat": now,
        "exp": now + exp_offset,
        "realm_access": {"roles": roles},
    }
    return jwt.encode(claims, _PRIVATE_PEM, algorithm=_ALGORITHM)


# ---------------------------------------------------------------------------
# CurrentUser mock factory
# ---------------------------------------------------------------------------


@dataclass
class _MockCurrentUser:
    sub: str
    tenant_id: str
    email: str
    name: str = ""
    roles: list[str] = field(default_factory=list)


def _mock_user(roles: list[str] = None, tenant_id: str = "tenant-int") -> _MockCurrentUser:
    if roles is None:
        roles = ["analyst"]
    return _MockCurrentUser(
        sub="user-int-test",
        tenant_id=tenant_id,
        email="int@example.com",
        name="Integration Test User",
        roles=roles,
    )


# ---------------------------------------------------------------------------
# App fixture with DB and JWKS mocked out
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client():
    """Create an httpx AsyncClient backed by the IAM FastAPI app.

    - DB session is replaced with a mock that no-ops flush/add.
    - JWKS fetch is patched to return our test public key PEM.
    - Lifespan hooks (tracing setup) are suppressed.
    """
    # Import app after patching so lifespan doesn't call real tracing setup
    with (
        patch("shared.utils.tracing.setup_tracing"),
        patch("shared.db.session.create_async_engine"),
        patch("shared.db.session.async_sessionmaker"),
    ):
        from app.main import create_app

        _app = create_app()

    # Build a mock DB session
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.rollback = AsyncMock()
    mock_db.execute = AsyncMock()

    # Patch get_db dependency
    async def _override_get_db():
        yield mock_db

    from shared.db.session import get_tenant_db
    _app.dependency_overrides[get_tenant_db] = _override_get_db

    transport = ASGITransport(app=_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, mock_db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health_endpoint_returns_200(self, client):
        ac, _ = client
        response = await ac.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "iam"


class TestMeEndpoint:
    @pytest.mark.asyncio
    async def test_me_endpoint_requires_auth(self, client):
        """GET /v1/auth/me without a bearer token must return 403 or 401."""
        ac, _ = client
        response = await ac.get("/v1/auth/me")
        assert response.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_me_endpoint_returns_user_info(self, client):
        """With a valid mocked current_user, /me should return the user profile."""
        ac, _ = client

        mock_user = _mock_user(roles=["analyst"])

        from shared.auth.middleware import get_current_user

        # Re-fetch the app from the client's transport
        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        response = await ac.get("/v1/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert data["tenant_id"] == "tenant-int"
        assert "analyst" in data["roles"]

        # Clean up override
        app.dependency_overrides.pop(get_current_user, None)


class TestAuditLogEndpoint:
    @pytest.mark.asyncio
    async def test_audit_log_admin_only(self, client):
        """GET /v1/audit/logs without auth must be rejected."""
        ac, _ = client
        response = await ac.get("/v1/audit/logs")
        assert response.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_audit_log_analyst_gets_403(self, client):
        """Analysts are not admin or partner — they must be blocked from audit logs."""
        ac, mock_db = client

        mock_user = _mock_user(roles=["analyst"])

        from shared.auth.middleware import get_current_user

        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        response = await ac.get("/v1/audit/logs")
        # Analyst does not have admin/partner — should be 403
        assert response.status_code == 403

        app.dependency_overrides.pop(get_current_user, None)

    @pytest.mark.asyncio
    async def test_audit_log_admin_returns_page(self, client):
        """Admin users should receive a paginated audit log response."""
        ac, mock_db = client

        mock_user = _mock_user(roles=["admin"])

        from shared.auth.middleware import get_current_user

        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        # Patch query_audit_logs to return empty result set
        with patch(
            "app.api.router.query_audit_logs",
            new=AsyncMock(return_value=([], 0)),
        ):
            response = await ac.get("/v1/audit/logs")

        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert data["total"] == 0
        assert data["page"] == 1

        app.dependency_overrides.pop(get_current_user, None)


class TestPermissionCheckEndpoint:
    @pytest.mark.asyncio
    async def test_permission_check_requires_auth(self, client):
        """POST /v1/permissions/check without auth must return 401 or 403."""
        ac, _ = client
        response = await ac.post(
            "/v1/permissions/check",
            json={"resource": "startup", "action": "read"},
        )
        assert response.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_permission_check_returns_bool(self, client):
        """Authenticated permission check must return a JSON body with allowed: bool."""
        ac, mock_db = client

        mock_user = _mock_user(roles=["analyst"])

        from shared.auth.middleware import get_current_user

        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        with patch(
            "app.api.router.write_audit_log",
            new=AsyncMock(),
        ):
            response = await ac.post(
                "/v1/permissions/check",
                json={"resource": "startup", "action": "create"},
            )

        assert response.status_code == 200
        data = response.json()
        assert "allowed" in data
        assert isinstance(data["allowed"], bool)
        assert data["allowed"] is True  # analyst can create startups

        app.dependency_overrides.pop(get_current_user, None)

    @pytest.mark.asyncio
    async def test_permission_check_deny_returns_false(self, client):
        """Analyst attempting to approve a memo must get allowed=False."""
        ac, mock_db = client

        mock_user = _mock_user(roles=["analyst"])

        from shared.auth.middleware import get_current_user

        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        with patch("app.api.router.write_audit_log", new=AsyncMock()):
            response = await ac.post(
                "/v1/permissions/check",
                json={"resource": "memo", "action": "approve"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["allowed"] is False
        assert data["reason"] != ""

        app.dependency_overrides.pop(get_current_user, None)

    @pytest.mark.asyncio
    async def test_permission_check_context_sensitivity(self, client):
        """Viewer should be denied restricted content via context."""
        ac, mock_db = client

        mock_user = _mock_user(roles=["viewer"])

        from shared.auth.middleware import get_current_user

        app = ac._transport.app  # type: ignore[attr-defined]
        app.dependency_overrides[get_current_user] = lambda: mock_user

        with patch("app.api.router.write_audit_log", new=AsyncMock()):
            response = await ac.post(
                "/v1/permissions/check",
                json={
                    "resource": "memo",
                    "action": "read",
                    "context": {"sensitivity": "restricted"},
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["allowed"] is False

        app.dependency_overrides.pop(get_current_user, None)
