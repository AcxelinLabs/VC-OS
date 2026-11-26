"""Founder quota from the memo service's side (specs F06-NR-02/03, F05-NR-07).

reserve → (generate) → commit on output / release otherwise, each call with the FOUNDER's own token
(F02-NR-10). If IAM cannot be reached the request is refused: an unchecked quota never means "free"
(F06-R-04).
"""

from __future__ import annotations

import os

import httpx

from shared.utils.logging import get_logger

logger = get_logger(__name__)
IAM_URL = os.getenv("IAM_SERVICE_URL", "http://iam:8000")


class QuotaRefused(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


class QuotaClient:
    def __init__(self, http: httpx.AsyncClient | None = None, base_url: str | None = None) -> None:
        self._http, self._base = http, (base_url or IAM_URL).rstrip("/")

    async def _post(self, path: str, token: str, body: dict | None = None) -> httpx.Response:
        headers = {"Authorization": f"Bearer {token}"}
        if self._http is not None:
            return await self._http.post(f"{self._base}{path}", headers=headers, json=body)
        async with httpx.AsyncClient(timeout=15) as client:
            return await client.post(f"{self._base}{path}", headers=headers, json=body)

    async def reserve(self, token: str, action: str = "improvement_memo") -> str:
        try:
            r = await self._post("/v1/quota/reserve", token, {"action": action})
        except httpx.HTTPError as exc:
            logger.error("quota_unreachable", error_type=type(exc).__name__)
            raise QuotaRefused(503, "Your plan's review allowance could not be checked; nothing was generated. "
                                    "Please retry.") from None
        if r.status_code == 201:
            return r.json()["reservation_id"]
        try:
            detail = r.json().get("detail") or r.text
        except ValueError:
            detail = r.text
        raise QuotaRefused(r.status_code if r.status_code in (402, 403) else 503, str(detail))

    async def finish(self, token: str, reservation_id: str, outcome: str) -> None:
        """commit | release. Best effort: a failed release only means the unit expires after 15 minutes."""
        try:
            r = await self._post(f"/v1/quota/{reservation_id}/{outcome}", token)
            if r.status_code >= 400:
                logger.error("quota_finish_failed", outcome=outcome, status=r.status_code)
        except httpx.HTTPError as exc:
            logger.error("quota_finish_failed", outcome=outcome, error_type=type(exc).__name__)
