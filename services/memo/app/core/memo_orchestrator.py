"""Coordinate all inputs and assemble a complete investment memo (specs F02-T04/T07/T09).

Fixed 2026-11-15: the four context fetches called endpoints that do not exist
(``GET /v1/retrieve?startup_id``, ``/v1/scores/{id}/latest``, ``/v1/financials/{id}/latest``,
``/v1/market/{id}/analysis``) with an EMPTY bearer token and swallowed every failure, so
memos were written from "N/A" with no evidence and nothing to cite. Now:
- real endpoints, the CALLER's bearer token (F02-NR-10);
- RAG evidence is required — without it no memo is generated (503);
- the other sources are optional; which ones were unavailable is recorded on the memo;
- every section goes through the AI guard; every factual sentence is cited or labelled
  ``[unsupported]`` (F02-NR-05); guard findings set ``review_required`` (F02-NR-03).
"""
from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger

from app.core.citation_builder import CitationBuilder
from app.core.grounding_verifier import make_verifier
from app.core.section_writer import SectionWriter
from app.core.template_manager import TemplateManager
from app.models.memo import Memo
from app.models.memo_version import MemoVersion

logger = get_logger(__name__)

RAG_URL = os.getenv("RAG_SERVICE_URL", "http://rag:8000")
SCREENING_URL = os.getenv("SCREENING_SERVICE_URL", "http://screening:8000")
FINANCIAL_URL = os.getenv("FINANCIAL_SERVICE_URL", "http://financial:8000")
MARKET_URL = os.getenv("MARKET_SERVICE_URL", "http://market-intel:8000")

_TIMEOUT = httpx.Timeout(30.0)
RAG_TOP_K = 20


class EvidenceUnavailable(RuntimeError):
    """RAG evidence could not be loaded — a memo without evidence is not generated."""


async def _request(method: str, url: str, headers: dict[str, str], label: str,
                   json_body: dict | None = None, http: httpx.AsyncClient | None = None) -> tuple[dict | None, str]:
    """Return (json or None, status) where status is ok | not_found | unavailable."""
    client = http or httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        resp = await client.request(method, url, headers=headers, json=json_body)
        if resp.status_code == 404:
            return None, "not_found"
        resp.raise_for_status()
        return resp.json(), "ok"
    except Exception as exc:  # noqa: BLE001 — recorded per source, never hidden
        logger.warning("memo_context_fetch_failed", source=label, error_type=type(exc).__name__)
        return None, "unavailable"
    finally:
        if http is None:
            await client.aclose()


def rag_chunks_from(response: dict) -> list[dict]:
    """RAG RetrieveResponse → the chunk dicts used for writing and citations."""
    chunks = []
    for item in response.get("chunks", []):
        citation = item.get("citation") or {}
        chunks.append({
            "text": item.get("text", ""),
            "chunk_id": citation.get("chunk_id", ""),
            "document_id": citation.get("document_id"),
            "document_name": citation.get("source_ref", "unknown"),
            "page_number": citation.get("page_number"),
        })
    return chunks


class MemoOrchestrator:
    """Orchestrates the generation of a complete investment memo."""

    def __init__(self, http: httpx.AsyncClient | None = None) -> None:
        self._writer = SectionWriter()
        self._citation_builder = CitationBuilder()
        self._template_manager = TemplateManager()
        self._http = http

    async def gather_context(self, startup_id: str, startup_name: str, auth_token: str) -> tuple[dict, dict]:
        headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else {}
        query = f"{startup_name} company product market traction team financials risks"
        (rag, rag_s), (score, score_s), (fin, fin_s), (market, market_s) = await asyncio.gather(
            _request("POST", f"{RAG_URL}/v1/retrieve", headers, "rag",
                     {"query": query, "top_k": RAG_TOP_K}, self._http),
            _request("GET", f"{SCREENING_URL}/v1/startups/{startup_id}/scorecard", headers, "screening", http=self._http),
            _request("GET", f"{FINANCIAL_URL}/v1/financial/{startup_id}/kpis", headers, "financial", http=self._http),
            _request("GET", f"{MARKET_URL}/v1/market/{startup_id}", headers, "market", http=self._http),
        )
        status = {"rag": rag_s, "screening": score_s, "financial": fin_s, "market": market_s}
        chunks = rag_chunks_from(rag) if rag else []
        if rag_s != "ok" or not chunks:
            raise EvidenceUnavailable(rag_s if rag_s != "ok" else "no_evidence")
        context = {"startup_name": startup_name, "rag_chunks": chunks, "score_data": score,
                   "financial_data": fin, "market_data": market}
        return context, status

    async def generate_memo(
        self,
        startup_id: str,
        startup_name: str,
        tenant_id: str,
        auth_token: str,
        db: AsyncSession,
        llm: BoundGuard,
        template: dict | None = None,
        created_by: str = "system",
    ) -> Memo:
        """Generate, ground and persist a memo. Raises ``EvidenceUnavailable`` or guard /
        provider errors; in that case nothing is persisted."""
        if template is None:
            template = self._template_manager.get_default_template("full_memo")
        sections = self._template_manager.get_sections_for_template(template)

        context, source_status = await self.gather_context(startup_id, startup_name, auth_token)
        chunks = context["rag_chunks"]

        sections_json: dict[str, dict[str, Any]] = {}
        recommendation: str | None = None
        unsupported_total = 0
        verifier = make_verifier(llm)       # stage-2 grounding (model-verified entailment, F02-T09)
        for section_name in sections:
            text, section_recommendation = self._writer.write_section(section_name, context, llm)
            annotated, citations, unsupported = self._citation_builder.ground(
                text, chunks, verifier=verifier, subject=startup_name)
            unsupported_total += len(unsupported)
            sections_json[section_name] = {
                "content": annotated,
                "citations": [CitationBuilder.citation_to_dict(c) for c in citations],
                "unsupported": unsupported,
            }
            if section_recommendation:
                recommendation = section_recommendation

        score = context.get("score_data") or {}
        memo = Memo(
            startup_id=startup_id,
            tenant_id=tenant_id,
            title=f"Investment Memo - {startup_name}",
            status="draft",
            sections_json=sections_json,
            composite_score=score.get("composite_score"),
            recommendation=recommendation,
            generated_by=created_by,
            current_version=1,
            review_required=llm.review_required,
            guard_flags_json=llm.codes() + ([f"grounding:unsupported_sentences:{unsupported_total}"]
                                            if unsupported_total else []),
            context_status_json=source_status,
        )
        db.add(memo)
        await db.flush()
        await db.refresh(memo)

        db.add(MemoVersion(
            memo_id=memo.id, tenant_id=tenant_id, version_number=1, sections_json=sections_json,
            changed_by=created_by, change_summary="Initial generation",
        ))
        await db.flush()
        try:
            await request_review(llm, entity_type="memo", entity_id=memo.id)
        except Exception as exc:  # noqa: BLE001 — flag persisted; publish can be retried
            logger.error("guard_review_publish_failed", error_type=type(exc).__name__)
        return memo
