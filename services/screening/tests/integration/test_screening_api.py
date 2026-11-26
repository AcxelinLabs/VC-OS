"""Integration tests for the Screening API endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from shared.auth.middleware import CurrentUser


def _mock_user(
    tenant_id: str = "test-tenant",
    roles: list[str] | None = None,
) -> CurrentUser:
    """Create a mock CurrentUser for tests."""
    return CurrentUser(
        sub=str(uuid.uuid4()),
        tenant_id=tenant_id,
        email="test@example.com",
        roles=roles or ["analyst", "admin", "partner"],
        name="Test User",
    )


@pytest.fixture
def mock_user() -> CurrentUser:
    return _mock_user()


@pytest.fixture
def client(mock_user: CurrentUser):
    """Create a test client with auth and DB dependencies overridden."""
    from shared.auth.middleware import get_current_user
    from shared.db.session import get_tenant_db

    async def override_get_current_user():
        return mock_user

    async def override_get_db():
        db = AsyncMock()
        db.execute = AsyncMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.rollback = AsyncMock()
        yield db

    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_tenant_db] = override_get_db

    with TestClient(app) as tc:
        yield tc

    app.dependency_overrides.clear()


class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    def test_health_returns_200(self) -> None:
        """The health endpoint should return 200 with service name."""
        with TestClient(app) as tc:
            response = tc.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "screening"


class TestStartupEndpoints:
    """Tests for /v1/startups endpoints."""

    def test_create_startup_stores_record(self, client: TestClient) -> None:
        """POST /v1/startups should return 201 with the created startup."""
        # Mock the DB to return a startup-like object after flush/refresh
        startup_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        mock_startup = MagicMock()
        mock_startup.id = startup_id
        mock_startup.tenant_id = "test-tenant"
        mock_startup.name = "TestCo"
        mock_startup.domain = "testco.com"
        mock_startup.sector = "fintech"
        mock_startup.stage = "seed"
        mock_startup.geo = "US"
        mock_startup.description = "A test startup"
        mock_startup.status = "new"
        mock_startup.metadata_json = {}
        mock_startup.entity_id = None
        mock_startup.created_at = now
        mock_startup.updated_at = None

        with patch("app.api.router.get_tenant_db"):
            db = AsyncMock()
            db.add = MagicMock()
            db.flush = AsyncMock()
            db.refresh = AsyncMock(side_effect=lambda obj: _apply_mock_attrs(obj, mock_startup))

            async def _override_db():
                yield db

            from shared.db.session import get_tenant_db

            app.dependency_overrides[get_tenant_db] = _override_db

            response = client.post(
                "/v1/startups",
                json={
                    "name": "TestCo",
                    "domain": "testco.com",
                    "sector": "fintech",
                    "stage": "seed",
                    "geo": "US",
                    "description": "A test startup",
                },
            )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "TestCo"
        assert data["sector"] == "fintech"
        assert data["status"] == "new"

    def test_list_startups_empty_for_new_tenant(self, client: TestClient) -> None:
        """GET /v1/startups should return an empty list for a tenant with no startups."""
        from shared.db.session import get_tenant_db

        async def _override_db():
            db = AsyncMock()
            # Mock count query
            count_result = MagicMock()
            count_result.scalar.return_value = 0
            # Mock list query
            list_result = MagicMock()
            list_result.scalars.return_value = MagicMock(all=MagicMock(return_value=[]))

            db.execute = AsyncMock(side_effect=[count_result, list_result])
            yield db

        app.dependency_overrides[get_tenant_db] = _override_db

        response = client.get("/v1/startups")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    def test_ranked_pipeline_sorted_by_score(self, client: TestClient) -> None:
        """GET /v1/pipeline/ranked should return startups sorted by composite_score desc."""
        from shared.db.session import get_tenant_db

        now = datetime.now(timezone.utc)
        startup_1_id = uuid.uuid4()
        startup_2_id = uuid.uuid4()
        scorecard_id = uuid.uuid4()

        # Create mock startup objects
        mock_startup_1 = MagicMock()
        mock_startup_1.id = startup_1_id
        mock_startup_1.tenant_id = "test-tenant"
        mock_startup_1.name = "HighScoreCo"
        mock_startup_1.domain = "highscore.com"
        mock_startup_1.sector = "fintech"
        mock_startup_1.stage = "seed"
        mock_startup_1.geo = "US"
        mock_startup_1.description = "High scorer"
        mock_startup_1.status = "screening"
        mock_startup_1.metadata_json = {}
        mock_startup_1.entity_id = None
        mock_startup_1.created_at = now
        mock_startup_1.updated_at = None

        mock_startup_2 = MagicMock()
        mock_startup_2.id = startup_2_id
        mock_startup_2.tenant_id = "test-tenant"
        mock_startup_2.name = "LowScoreCo"
        mock_startup_2.domain = "lowscore.com"
        mock_startup_2.sector = "healthtech"
        mock_startup_2.stage = "series_a"
        mock_startup_2.geo = "EU"
        mock_startup_2.description = "Low scorer"
        mock_startup_2.status = "screening"
        mock_startup_2.metadata_json = {}
        mock_startup_2.entity_id = None
        mock_startup_2.created_at = now
        mock_startup_2.updated_at = None

        # Create mock score results
        mock_score_1 = MagicMock()
        mock_score_1.id = uuid.uuid4()
        mock_score_1.tenant_id = "test-tenant"
        mock_score_1.startup_id = startup_1_id
        mock_score_1.scorecard_id = scorecard_id
        mock_score_1.composite_score = 85.0
        mock_score_1.dimension_scores_json = {"market_size": 18.0}
        mock_score_1.strengths_json = ["Strong market"]
        mock_score_1.weaknesses_json = []
        mock_score_1.recommendation = "advance"
        mock_score_1.explanation = "Strong startup"
        mock_score_1.scored_at = now
        mock_score_1.created_at = now
        mock_score_1.updated_at = None

        mock_score_2 = MagicMock()
        mock_score_2.id = uuid.uuid4()
        mock_score_2.tenant_id = "test-tenant"
        mock_score_2.startup_id = startup_2_id
        mock_score_2.scorecard_id = scorecard_id
        mock_score_2.composite_score = 35.0
        mock_score_2.dimension_scores_json = {"market_size": 5.0}
        mock_score_2.strengths_json = []
        mock_score_2.weaknesses_json = ["Weak market"]
        mock_score_2.recommendation = "pass"
        mock_score_2.explanation = "Weak startup"
        mock_score_2.scored_at = now
        mock_score_2.created_at = now
        mock_score_2.updated_at = None

        async def _override_db():
            db = AsyncMock()

            # First call: get startups; second+ calls: get scores per startup
            startups_result = MagicMock()
            startups_result.scalars.return_value = MagicMock(
                all=MagicMock(return_value=[mock_startup_1, mock_startup_2])
            )

            score_result_1 = MagicMock()
            score_result_1.scalar_one_or_none.return_value = mock_score_1

            score_result_2 = MagicMock()
            score_result_2.scalar_one_or_none.return_value = mock_score_2

            db.execute = AsyncMock(
                side_effect=[startups_result, score_result_1, score_result_2]
            )
            yield db

        app.dependency_overrides[get_tenant_db] = _override_db

        response = client.get("/v1/pipeline/ranked")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        # First should be the higher score
        assert data[0]["composite_score"] == 85.0
        assert data[1]["composite_score"] == 35.0
        assert data[0]["startup"]["name"] == "HighScoreCo"
        assert data[1]["startup"]["name"] == "LowScoreCo"


def _apply_mock_attrs(target, source) -> None:
    """Copy attributes from a mock source onto target (used for db.refresh simulation)."""
    for attr in [
        "id", "tenant_id", "name", "domain", "sector", "stage", "geo",
        "description", "status", "metadata_json", "entity_id",
        "created_at", "updated_at",
    ]:
        setattr(target, attr, getattr(source, attr))
