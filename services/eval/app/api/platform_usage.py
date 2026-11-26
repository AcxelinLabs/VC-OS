"""Platform cost report (specs F29-NR-12) — platform admins / viewers of the platform tenant only.

Reads ONLY ``platform_usage_records`` (content-free mirror owned by the platform tenant; the
session is bound to the platform tenant, so RLS shows nothing else). Per tenant and ISO week:
commercial model cost, paid-tool cost, calls. No tenant content, no user ids.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.usage_report import iso_week_label, week_start
from shared.auth.middleware import CurrentUser, _deny, get_current_user
from shared.auth.platform import PLATFORM_ADMIN, PLATFORM_VIEWER, has_platform_role, platform_tenant_id
from shared.db.session import get_tenant_db

router = APIRouter(prefix="/v1/platform", tags=["platform"])

_SQL = text("""
SELECT subject_tenant_id, date_trunc('week', occurred_at AT TIME ZONE 'UTC') AS week_start,
       sum(CASE WHEN kind = 'llm' AND hosting = 'api' THEN cost_usd ELSE 0 END) AS llm_cost,
       sum(CASE WHEN kind = 'tool' THEN cost_usd ELSE 0 END) AS tool_cost,
       sum(CASE WHEN kind = 'llm' THEN calls ELSE 0 END) AS llm_calls,
       sum(CASE WHEN kind = 'tool' THEN calls ELSE 0 END) AS tool_calls
FROM platform_usage_records
WHERE tenant_id = :platform AND occurred_at >= :since AND occurred_at < :until
GROUP BY 1, 2
""")


async def platform_reader(user: Annotated[CurrentUser, Depends(get_current_user)], request: Request) -> CurrentUser:
    if not has_platform_role(user, PLATFORM_ADMIN, PLATFORM_VIEWER):
        raise _deny(request, "not_platform_user", status.HTTP_403_FORBIDDEN, "Forbidden", user)
    return user


class TenantWeek(BaseModel):
    week: str
    commercial_llm_cost_usd: float
    tool_cost_usd: float
    total_cost_usd: float
    llm_calls: int
    tool_calls: int


class TenantUsage(BaseModel):
    tenant_id: str
    total_cost_usd: float
    weeks: list[TenantWeek]


class PlatformUsage(BaseModel):
    weeks: list[str]
    current_week_in_progress: bool
    total_cost_usd: float
    tenants: list[TenantUsage]


async def platform_usage(db: AsyncSession, weeks: int, now: datetime | None = None) -> PlatformUsage:
    current = week_start(now or datetime.now(timezone.utc))
    starts = [current - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    labels = [iso_week_label(s) for s in starts]
    rows = (await db.execute(_SQL, {"platform": platform_tenant_id(), "since": starts[0],
                                    "until": current + timedelta(weeks=1)})).all()
    by_tenant: dict[str, dict[str, TenantWeek]] = {}
    for r in rows:
        label = iso_week_label(r.week_start.replace(tzinfo=timezone.utc))
        llm, tool = Decimal(r.llm_cost or 0), Decimal(r.tool_cost or 0)
        by_tenant.setdefault(r.subject_tenant_id, {})[label] = TenantWeek(
            week=label, commercial_llm_cost_usd=float(round(llm, 6)), tool_cost_usd=float(round(tool, 6)),
            total_cost_usd=float(round(llm + tool, 6)), llm_calls=int(r.llm_calls or 0), tool_calls=int(r.tool_calls or 0))
    tenants = []
    for tenant, per_week in by_tenant.items():
        filled = [per_week.get(w) or TenantWeek(week=w, commercial_llm_cost_usd=0, tool_cost_usd=0, total_cost_usd=0,
                                                llm_calls=0, tool_calls=0) for w in labels]
        tenants.append(TenantUsage(tenant_id=tenant, total_cost_usd=round(sum(w.total_cost_usd for w in filled), 6),
                                   weeks=filled))
    tenants.sort(key=lambda t: (-t.total_cost_usd, t.tenant_id))
    return PlatformUsage(weeks=labels, current_week_in_progress=True,
                         total_cost_usd=round(sum(t.total_cost_usd for t in tenants), 6), tenants=tenants)


Reader = Annotated[CurrentUser, Depends(platform_reader)]
Db = Annotated[AsyncSession, Depends(get_tenant_db)]


@router.get("/usage/weekly", response_model=PlatformUsage)
async def get_platform_usage(user: Reader, db: Db, weeks: int = Query(12, ge=1, le=104)) -> PlatformUsage:
    return await platform_usage(db, weeks)


@router.get("/usage/weekly.csv")
async def get_platform_usage_csv(user: Reader, db: Db, weeks: int = Query(12, ge=1, le=104)) -> Response:
    report = await platform_usage(db, weeks)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["tenant_id", "week", "commercial_llm_cost_usd", "tool_cost_usd", "total_cost_usd",
                     "llm_calls", "tool_calls"])
    for t in report.tenants:
        for w in t.weeks:
            writer.writerow([t.tenant_id, w.week, f"{w.commercial_llm_cost_usd:.6f}", f"{w.tool_cost_usd:.6f}",
                             f"{w.total_cost_usd:.6f}", w.llm_calls, w.tool_calls])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="vcos-ai-cost-{report.weeks[-1]}.csv"'})
