"""
Phase 1 integration test fixtures.
Requires: docker-compose.infra.yml running (make infra-up).
Uses testcontainers if INTEGRATION_USE_CONTAINERS=true (CI mode).
"""
import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Override DB URL for tests (uses a separate test DB schema)
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://vcosadmin:changeme_dev@localhost:5432/vcos",
)
TEST_TENANT_ID = "test-tenant-integration"
TEST_USER_ID = str(uuid.uuid4())


@pytest.fixture(scope="session")
def event_loop_policy():
    import asyncio
    return asyncio.DefaultEventLoopPolicy()


@pytest_asyncio.fixture(scope="session")
async def db_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine):
    SessionLocal = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        yield session
        await session.rollback()


@pytest.fixture
def tenant_id():
    return TEST_TENANT_ID


@pytest.fixture
def mock_current_user(tenant_id):
    from shared.auth.middleware import CurrentUser
    return CurrentUser(
        sub=TEST_USER_ID,
        tenant_id=tenant_id,
        email="analyst@vcfund.com",
        roles=["analyst"],
        name="Test Analyst",
    )


@pytest.fixture
def partner_user(tenant_id):
    from shared.auth.middleware import CurrentUser
    return CurrentUser(
        sub=str(uuid.uuid4()),
        tenant_id=tenant_id,
        email="partner@vcfund.com",
        roles=["partner"],
        name="Test Partner",
    )


@pytest.fixture
def admin_user(tenant_id):
    from shared.auth.middleware import CurrentUser
    return CurrentUser(
        sub=str(uuid.uuid4()),
        tenant_id=tenant_id,
        email="admin@vcfund.com",
        roles=["admin"],
        name="Test Admin",
    )
