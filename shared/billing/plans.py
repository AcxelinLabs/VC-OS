"""Founder plans and limits (specs F06-NR-01/07; config/plans.yaml is the only source).

A plan whose limit for an action is ``None`` has not been set by the owner: it cannot be bought and
``limit_for`` refuses it (fail safe — a missing number never means "unlimited", F06-R-04).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CONFIG = Path(__file__).resolve().parents[2] / "config" / "plans.yaml"
COUNTED_ACTIONS = ("improvement_memo",)
FREE = "free"


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    mode: Literal["free", "subscription", "one_time"]
    limits: dict[str, int | None]
    amount_usd: float | None = Field(default=None, gt=0)
    price_env: str | None = None
    valid_days: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _consistent(self) -> "Plan":
        unknown = set(self.limits) - set(COUNTED_ACTIONS)
        if unknown:
            raise ValueError(f"unknown counted actions {sorted(unknown)}")
        if any(v is not None and v < 0 for v in self.limits.values()):
            raise ValueError("limits must be >= 0")
        if self.mode != "free" and (not self.price_env or not self.amount_usd):
            raise ValueError("paid plans need price_env and amount_usd")
        if self.mode == "one_time" and not self.valid_days:
            raise ValueError("one-time plans need valid_days")
        return self

    def purchasable(self) -> bool:
        return self.mode != "free" and all(self.limits.get(a) is not None for a in COUNTED_ACTIONS)


class Plans(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    window_days: int = Field(gt=0)
    plans: dict[str, Plan]

    @model_validator(mode="after")
    def _has_free(self) -> "Plans":
        free = self.plans.get(FREE)
        if free is None or free.mode != "free" or any(free.limits.get(a) is None for a in COUNTED_ACTIONS):
            raise ValueError("a 'free' plan with every limit set is required (the fail-safe default)")
        return self

    def limit_for(self, plan: str, action: str) -> int:
        """The limit of ``plan`` for ``action``; an unknown or unset plan gets the Free limit (fail safe)."""
        chosen = self.plans.get(plan)
        value = chosen.limits.get(action) if chosen else None
        if value is None:
            value = self.plans[FREE].limits[action]
        return int(value)


def load_plans(path: Path | None = None) -> Plans:
    return Plans.model_validate(yaml.safe_load((path or CONFIG).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def plans() -> Plans:
    return load_plans()
