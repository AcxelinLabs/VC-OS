"""Unit tests for the SignalExtractor."""
from __future__ import annotations

import httpx
import pytest

from app.core.signal_extractor import SignalExtractor


@pytest.fixture
def extractor() -> SignalExtractor:
    return SignalExtractor(rag_base_url="http://test-rag:8000")


class TestSignalExtractor:
    """Tests for SignalExtractor.extract_signals."""

    @pytest.mark.asyncio
    async def test_signal_extractor_calls_rag_service(
        self, extractor: SignalExtractor, httpx_mock
    ) -> None:
        """extract_signals should POST to the RAG service for each dimension."""
        dimensions = ["market_size", "traction"]

        for _dim in dimensions:
            httpx_mock.add_response(
                url="http://test-rag:8000/v1/retrieve",
                method="POST",
                json={
                    "results": [
                        {"text": "TAM is $5B", "score": 0.9},
                        {"text": "Growing market", "score": 0.85},
                    ]
                },
            )

        result = await extractor.extract_signals(
            startup_id="test-startup-id",
            tenant_id="tenant-1",
            auth_token="test-token",
            dimensions=dimensions,
        )

        # Should have made one call per dimension
        assert len(httpx_mock.get_requests()) == 2
        # Each dimension should have the snippets returned
        assert len(result["market_size"]) == 2
        assert len(result["traction"]) == 2
        assert result["market_size"][0] == "TAM is $5B"

    @pytest.mark.asyncio
    async def test_signal_extractor_returns_empty_on_rag_unavailable(
        self, extractor: SignalExtractor, httpx_mock
    ) -> None:
        """When the RAG service is unavailable, empty lists should be returned."""
        httpx_mock.add_exception(
            httpx.ConnectError("Connection refused"),
            url="http://test-rag:8000/v1/retrieve",
        )

        result = await extractor.extract_signals(
            startup_id="test-startup-id",
            tenant_id="tenant-1",
            auth_token="test-token",
            dimensions=["market_size"],
        )

        assert result == {"market_size": []}

    @pytest.mark.asyncio
    async def test_signal_extractor_returns_dict_keyed_by_dimension(
        self, extractor: SignalExtractor, httpx_mock
    ) -> None:
        """Result should be a dict keyed by dimension name."""
        dimensions = ["market_size", "founder_quality", "traction"]

        for _dim in dimensions:
            httpx_mock.add_response(
                url="http://test-rag:8000/v1/retrieve",
                method="POST",
                json={"results": [{"text": "Signal for dimension", "score": 0.8}]},
            )

        result = await extractor.extract_signals(
            startup_id="test-startup-id",
            tenant_id="tenant-1",
            auth_token="test-token",
            dimensions=dimensions,
        )

        assert isinstance(result, dict)
        for dim in dimensions:
            assert dim in result
            assert isinstance(result[dim], list)

    @pytest.mark.asyncio
    async def test_signal_extractor_handles_http_error(
        self, extractor: SignalExtractor, httpx_mock
    ) -> None:
        """HTTP errors from the RAG service result in empty signal lists."""
        httpx_mock.add_response(
            url="http://test-rag:8000/v1/retrieve",
            method="POST",
            status_code=500,
            json={"error": "Internal server error"},
        )

        result = await extractor.extract_signals(
            startup_id="test-startup-id",
            tenant_id="tenant-1",
            auth_token="test-token",
            dimensions=["market_size"],
        )

        assert result == {"market_size": []}
