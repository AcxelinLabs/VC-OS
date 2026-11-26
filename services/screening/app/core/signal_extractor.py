"""Signal extractor — retrieves evidence for each scoring dimension from the RAG service."""
from __future__ import annotations

import os

import httpx

from shared.utils.logging import get_logger

logger = get_logger(__name__)

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://rag:8000")

# Timeout for each RAG call (seconds)
_RAG_TIMEOUT = float(os.getenv("RAG_TIMEOUT_SECONDS", "10.0"))


class SignalExtractor:
    """Calls the RAG retrieval endpoint to gather evidence for scoring dimensions."""

    def __init__(self, rag_base_url: str = RAG_SERVICE_URL) -> None:
        self._rag_base_url = rag_base_url.rstrip("/")

    async def extract_signals(
        self,
        startup_id: str,
        tenant_id: str,
        auth_token: str,
        dimensions: list[str],
    ) -> dict[str, list[str]]:
        """
        For each dimension, POST to the RAG retrieve endpoint with a targeted query.

        Returns a dict keyed by dimension name, where each value is a list of
        relevant text snippets returned by the RAG service.

        If the RAG service is unavailable or returns an error for a given
        dimension, that dimension's list will be empty (graceful degradation).
        """
        results: dict[str, list[str]] = {}

        async with httpx.AsyncClient(timeout=_RAG_TIMEOUT) as client:
            for dimension in dimensions:
                query = f"What is the {dimension} signal for this startup?"
                snippets = await self._retrieve_dimension(
                    client=client,
                    startup_id=startup_id,
                    tenant_id=tenant_id,
                    auth_token=auth_token,
                    dimension=dimension,
                    query=query,
                )
                results[dimension] = snippets

        return results

    async def _retrieve_dimension(
        self,
        client: httpx.AsyncClient,
        startup_id: str,
        tenant_id: str,
        auth_token: str,
        dimension: str,
        query: str,
    ) -> list[str]:
        """
        Call POST {RAG_SERVICE_URL}/v1/retrieve for a single dimension.
        Returns a list of text snippet strings, or [] on failure.
        """
        url = f"{self._rag_base_url}/v1/retrieve"
        payload = {
            "query": query,
            "startup_id": startup_id,
            "tenant_id": tenant_id,
            "top_k": 5,
        }
        headers = {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
        }

        try:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            # RAG service returns {"results": [{"text": "...", "score": 0.9}, ...]}
            raw_results = data.get("results", [])
            snippets: list[str] = []
            for item in raw_results:
                if isinstance(item, dict):
                    text = item.get("text", "")
                elif isinstance(item, str):
                    text = item
                else:
                    text = str(item)
                if text:
                    snippets.append(text)
            return snippets
        except httpx.TimeoutException:
            logger.warning(
                "RAG service timed out for dimension=%s startup_id=%s",
                dimension,
                startup_id,
            )
            return []
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "RAG service HTTP error %s for dimension=%s: %s",
                exc.response.status_code,
                dimension,
                exc,
            )
            return []
        except Exception as exc:
            logger.warning(
                "RAG service unavailable for dimension=%s: %s",
                dimension,
                exc,
            )
            return []
