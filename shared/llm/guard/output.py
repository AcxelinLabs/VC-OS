"""Structured-output validation (specs F02-NR-04, rule F02-R-04).

Model output is parsed and validated against a pydantic model. The guard retries once;
a second failure raises :class:`GuardOutputInvalid` — callers must not substitute a
default score or an empty "no findings" result.
"""

from __future__ import annotations

import json
import re
from typing import Annotated, Any, get_args, get_origin

from pydantic import BaseModel, TypeAdapter, ValidationError

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class GuardOutputInvalid(Exception):
    """The model did not return valid structured output after the retry. Fail closed."""


def extract_json(raw: str) -> Any:
    text = _FENCE.sub("", raw.strip()).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ValueError("no JSON value in model output")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    if end <= start:
        raise ValueError("no JSON value in model output")
    return json.loads(text[start:end + 1])


def validate(raw: str, schema: Any) -> Any:
    """Parse ``raw`` as ``schema`` (pydantic model, or a type such as ``list[Model]``/``float``)."""
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        return schema.model_validate(extract_json(raw))
    adapter = TypeAdapter(schema)
    base = get_args(schema)[0] if get_origin(schema) is Annotated else schema
    if base in (float, int):  # plain or bounded number, e.g. Annotated[float, Field(ge=0, le=10)]
        match = re.search(r"-?\d+(?:\.\d+)?", raw)
        if not match:
            raise ValueError("no number in model output")
        return adapter.validate_python(match.group())
    return adapter.validate_python(extract_json(raw))


def json_schema_for(schema: Any) -> dict:
    """JSON schema of an output spec (pydantic model, list[Model], bounded number, ...)."""
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        return schema.model_json_schema()
    return TypeAdapter(schema).json_schema()


RETRY_NOTE = (
    "\n\nYour previous answer could not be parsed. Reply again with ONLY the requested "
    "output format and nothing else."
)

__all__ = ["GuardOutputInvalid", "RETRY_NOTE", "ValidationError", "extract_json", "json_schema_for", "validate"]
