"""Weekly per-tenant usage and cost (specs F19-NR-20).

Weeks are ISO weeks (Monday 00:00 UTC to the next Monday). A week's figures are the exact sums
of that tenant's usage records (app/models/usage_record.py), whose costs were computed from the
F19 catalog prices at call time. Commercial = API-hosted models; self-hosted models are listed
with their tokens and cost 0. Queries filter on the tenant explicitly AND run under RLS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = text("""
SELECT date_trunc('week', occurred_at AT TIME ZONE 'UTC') AS week_start,
       kind, hosting, model, purpose,
       count(*) AS records, sum(calls) AS calls,
       sum(input_tokens) AS input_tokens, sum(output_tokens) AS output_tokens,
       sum(cache_write_tokens) AS cache_write_tokens, sum(cache_read_tokens) AS cache_read_tokens,
       sum(cost_usd) AS cost_usd,
       sum(CASE WHEN escalated THEN 1 ELSE 0 END) AS escalated
FROM usage_records
WHERE tenant_id = :tenant AND occurred_at >= :since AND occurred_at < :until
GROUP BY 1, 2, 3, 4, 5
""")


def week_start(moment: datetime) -> datetime:
    """Monday 00:00 UTC of the ISO week containing ``moment``."""
    moment = moment.astimezone(timezone.utc) if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


def iso_week_label(start: datetime) -> str:
    year, week, _ = start.isocalendar()
    return f"{year}-W{week:02d}"


@dataclass
class Line:
    key: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: Decimal = Decimal(0)


@dataclass
class WeekUsage:
    week: str
    week_start: datetime
    in_progress: bool
    commercial_llm_cost_usd: Decimal = Decimal(0)
    tool_cost_usd: Decimal = Decimal(0)
    llm_calls: int = 0
    tool_calls: int = 0
    escalations: int = 0
    by_model: dict[str, Line] = field(default_factory=dict)
    by_purpose: dict[str, Line] = field(default_factory=dict)

    @property
    def total_cost_usd(self) -> Decimal:
        return self.commercial_llm_cost_usd + self.tool_cost_usd


def _add(line: Line, row) -> None:
    line.calls += int(row.calls or 0)
    line.input_tokens += int(row.input_tokens or 0)
    line.output_tokens += int(row.output_tokens or 0)
    line.cache_write_tokens += int(row.cache_write_tokens or 0)
    line.cache_read_tokens += int(row.cache_read_tokens or 0)
    line.cost_usd += Decimal(row.cost_usd or 0)


async def weekly_usage(db: AsyncSession, tenant_id: str, weeks: int = 12,
                       now: datetime | None = None) -> list[WeekUsage]:
    """The last ``weeks`` ISO weeks (current week last, marked in progress), zero weeks included."""
    if not 1 <= weeks <= 104:
        raise ValueError("weeks must be between 1 and 104")
    current = week_start(now or datetime.now(timezone.utc))
    starts = [current - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    out = {s: WeekUsage(week=iso_week_label(s), week_start=s, in_progress=(s == current)) for s in starts}
    rows = (await db.execute(_SQL, {"tenant": tenant_id, "since": starts[0],
                                    "until": current + timedelta(weeks=1)})).all()
    for row in rows:
        start = row.week_start.replace(tzinfo=timezone.utc)
        w = out[start]
        if row.kind == "tool":
            w.tool_cost_usd += Decimal(row.cost_usd or 0)
            w.tool_calls += int(row.calls or 0)
        else:
            if row.hosting == "api":
                w.commercial_llm_cost_usd += Decimal(row.cost_usd or 0)
            w.llm_calls += int(row.calls or 0)
            w.escalations += int(row.escalated or 0)
        _add(w.by_model.setdefault(row.model, Line(row.model)), row)
        _add(w.by_purpose.setdefault(row.purpose, Line(row.purpose)), row)
    return [out[s] for s in starts]
