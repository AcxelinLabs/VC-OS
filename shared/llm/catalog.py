"""Model + paid-tool catalog (specs F19-NR-01, NR-12, NR-15, NR-20).

``config/llm/models.yaml`` is the only place model ids and prices are written; this module loads
and validates it (unknown fields, duplicate keys, invalid enums and negative prices are errors —
the service refuses to start rather than route on a broken catalog). ``VCOS_LLM_CONFIG_DIR``
overrides the directory (default: ``<repo>/config/llm``).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DataClass = Literal["C1", "C2", "C3", "C4"]


def config_dir() -> Path:
    return Path(os.getenv("VCOS_LLM_CONFIG_DIR") or Path(__file__).resolve().parents[2] / "config" / "llm")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Price(_Strict):
    """USD per million tokens."""
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_write: float = Field(ge=0)
    cache_read: float = Field(ge=0)


class LongPromptPrice(Price):
    threshold_tokens: int = Field(gt=0)


class Quality(_Strict):
    score: float = Field(ge=0, le=1)
    evidence: str = Field(min_length=5)


class CatalogModel(_Strict):
    key: str
    provider: Literal["anthropic", "ollama"]
    model: str = Field(min_length=1)
    license: Literal["open-source", "commercial"]
    hosting: Literal["self-hosted", "api"]
    class_: str = Field(alias="class")
    capabilities: tuple[Literal["chat", "json", "embedding", "prompt_cache", "batch"], ...]
    allowed_data_classes: tuple[DataClass, ...]
    residency: str
    status: Literal["active", "deprecated", "disabled"]
    price: Price
    price_long_prompt: LongPromptPrice | None = None
    thinks_by_default: bool = False
    # Ollama reasoning models (2026-11-26): passed as the request's "think" — False turns thinking off (Qwen3),
    # "low"/"medium"/"high" sets the effort (gpt-oss cannot turn it off). None = the model's default.
    ollama_think: bool | Literal["low", "medium", "high"] | None = None
    embedding_dimensions: int | None = None
    reindex_required_on_change: bool = False
    quality: dict[str, Quality] = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    @model_validator(mode="after")
    def _consistent(self) -> "CatalogModel":
        if self.key != f"{self.provider}:{self.model}":
            raise ValueError(f"key {self.key!r} must be '<provider>:<model>'")
        if "C4" in self.allowed_data_classes:
            raise ValueError(f"{self.key}: C4 data may not be sent to any model (F02-NR-07)")
        if self.hosting == "api" and "C3" in self.allowed_data_classes:
            raise ValueError(f"{self.key}: C3 data goes to self-hosted models only (owner decision 2026-11-19)")
        return self

    def cost_usd(self, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0,
                 cache_read_tokens: int = 0) -> float:
        prompt_tokens = input_tokens + cache_write_tokens + cache_read_tokens
        p: Price = self.price
        if self.price_long_prompt and prompt_tokens > self.price_long_prompt.threshold_tokens:
            p = self.price_long_prompt
        return (input_tokens * p.input + output_tokens * p.output + cache_write_tokens * p.cache_write
                + cache_read_tokens * p.cache_read) / 1_000_000

    def unit_cost(self) -> float:
        """Ordering key for "cheapest": input + output price per million tokens."""
        return self.price.input + self.price.output


class CatalogTool(_Strict):
    key: str
    provider: str
    kind: Literal["web_search"]
    status: Literal["active", "deprecated", "disabled"]
    credits_per_call: float | None = None
    price_per_credit: float | None = None
    price_per_call: float | None = Field(default=None, ge=0)
    price_source: str | None = None


class Catalog(_Strict):
    version: str
    models: tuple[CatalogModel, ...]
    tools: tuple[CatalogTool, ...] = ()

    @field_validator("models")
    @classmethod
    def _unique(cls, models):
        keys = [m.key for m in models]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate model keys in the catalog")
        return models

    def get(self, key: str) -> CatalogModel:
        for m in self.models:
            if m.key == key:
                return m
        raise KeyError(key)

    def tool(self, key: str) -> CatalogTool:
        for t in self.tools:
            if t.key == key:
                return t
        raise KeyError(key)

    def of_class(self, cls: str) -> list[CatalogModel]:
        return [m for m in self.models if m.class_ == cls and m.status == "active"]


def load_catalog(path: Path | None = None) -> Catalog:
    data = yaml.safe_load((path or config_dir() / "models.yaml").read_text(encoding="utf-8"))
    return Catalog.model_validate(data)


@lru_cache(maxsize=1)
def catalog() -> Catalog:
    return load_catalog()
