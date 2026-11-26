"""Tenant usage & cost API (specs F19-NR-20) — tenant admins only.

``GET /v1/usage/weekly`` returns the tenant's ISO-week usage: commercial model cost (catalog prices
× input/output/cached tokens), paid-tool cost (web searches), calls, and breakdowns by model and
by purpose. Open to admins of ANY tenant type (VC firm or startup workspace): each sees only its
own tenant (explicit filter + RLS). Everyone else gets 403.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.usage_report import WeekUsage, weekly_usage
from app.schemas.usage import UsageLine, UsageWeek, WeeklyUsageReport
from shared.auth.middleware import CurrentUser, require_roles
from shared.db.session import get_tenant_db
from shared.llm.catalog import catalog

router = APIRouter(tags=["usage"])


def _lines(lines) -> list[UsageLine]:
    return sorted((UsageLine(key=l.key, calls=l.calls, input_tokens=l.input_tokens, output_tokens=l.output_tokens,
                             cache_write_tokens=l.cache_write_tokens, cache_read_tokens=l.cache_read_tokens,
                             cost_usd=float(round(l.cost_usd, 6))) for l in lines.values()),
                  key=lambda l: (-l.cost_usd, l.key))


def _week(w: WeekUsage) -> UsageWeek:
    return UsageWeek(week=w.week, week_start=w.week_start, in_progress=w.in_progress,
                     commercial_llm_cost_usd=float(round(w.commercial_llm_cost_usd, 6)),
                     tool_cost_usd=float(round(w.tool_cost_usd, 6)),
                     total_cost_usd=float(round(w.total_cost_usd, 6)),
                     llm_calls=w.llm_calls, tool_calls=w.tool_calls, escalations=w.escalations,
                     by_model=_lines(w.by_model), by_purpose=_lines(w.by_purpose))


@router.get("/v1/usage/weekly", response_model=WeeklyUsageReport)
async def get_weekly_usage(
    user: Annotated[CurrentUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    weeks: int = Query(12, ge=1, le=104, description="Number of ISO weeks, current week last"),
) -> WeeklyUsageReport:
    rows = await weekly_usage(db, user.tenant_id, weeks)
    return WeeklyUsageReport(tenant_id=user.tenant_id, currency="USD", price_catalog_version=catalog().version,
                             weeks=[_week(w) for w in rows])
