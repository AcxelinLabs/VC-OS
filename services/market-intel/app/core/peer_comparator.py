"""Compare a startup to its funded peers using LLM analysis."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_MAX_PEERS = 5


def _normalise_sector(value: str) -> str:
    return value.strip().lower()


class PeerComparison(BaseModel):
    """The only shape accepted from the model (F02-NR-04)."""

    comparison_summary: str = Field(min_length=1)
    relative_positioning: Literal["ahead", "inline", "behind"]
    key_differentiators: list[str] = Field(default_factory=list, max_length=20)


class PeerComparator:
    """Filter funded peers and compare a startup against them via Claude ANALYSIS."""

    # ------------------------------------------------------------------
    # Peer selection
    # ------------------------------------------------------------------

    def find_peers(
        self,
        sector: str,
        stage: str,
        funded_companies: list[dict],
    ) -> list[dict]:
        """Return up to 5 funded companies matching *sector* and *stage*.

        Each element in *funded_companies* is expected to have at least:
        ``sector`` and ``stage`` keys (case-insensitive comparison).
        Additional keys are passed through unchanged.
        """
        target_sector = _normalise_sector(sector)
        target_stage = stage.strip().lower()

        peers = [
            company
            for company in funded_companies
            if (
                _normalise_sector(company.get("sector", "")) == target_sector
                and company.get("stage", "").strip().lower() == target_stage
            )
        ]

        return peers[:_MAX_PEERS]

    # ------------------------------------------------------------------
    # Peer comparison
    # ------------------------------------------------------------------

    def compare_to_peers(self, startup: dict, peers: list[dict], llm: BoundGuard) -> dict:
        """Compare *startup* against *peers* through the AI guard (F02).

        Returns {comparison_summary, relative_positioning (ahead|inline|behind),
        key_differentiators}. No peers → rule-based "no peers" result without a call. A failed
        call or invalid output twice raises — the old "inline" default looked like a real
        assessment (F02-R-04).
        """
        if not peers:
            return {
                "comparison_summary": "No comparable peers found for this sector and stage.",
                "relative_positioning": "inline",
                "key_differentiators": [],
            }
        instructions = (
            "Compare the startup (record 'startup') with its funded peers (records 'peer-N') and give a "
            'concise competitive assessment. Reply with ONLY JSON: {"comparison_summary": "<2-4 sentences>", '
            '"relative_positioning": "ahead|inline|behind", "key_differentiators": ["<item>", ...]}'
        )
        untrusted = [llm.untrusted(json.dumps(startup, sort_keys=True, default=str), source="record", ref="startup")]
        untrusted += [llm.untrusted(json.dumps(p, sort_keys=True, default=str), source="record", ref=f"peer-{i}")
                      for i, p in enumerate(peers)]
        result = llm.for_purpose("market.peers").complete(
            TaskType.ANALYSIS, instructions, untrusted=untrusted, max_tokens=1024, output=PeerComparison)
        return result.data.model_dump()
