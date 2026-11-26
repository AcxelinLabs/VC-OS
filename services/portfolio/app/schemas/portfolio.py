import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Health Score
# ---------------------------------------------------------------------------

class PortfolioHealthScoreRead(BaseModel):
    id: uuid.UUID
    startup_id: uuid.UUID
    overall_score: float
    dimensions_json: dict
    kpis_snapshot_json: dict
    scored_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------

class PortfolioAlertRead(BaseModel):
    id: uuid.UUID
    startup_id: uuid.UUID
    alert_type: str
    severity: str
    title: str
    description: str
    metric_name: str | None = None
    threshold_value: float | None = None
    actual_value: float | None = None
    acknowledged: bool
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PortfolioAlertAcknowledge(BaseModel):
    alert_id: str


# ---------------------------------------------------------------------------
# Watchlist
# ---------------------------------------------------------------------------

class WatchlistConfigCreate(BaseModel):
    alert_thresholds_json: dict = Field(
        default_factory=lambda: {
            "runway_months": 6,
            "burn_multiple": 5,
            "churn_rate_pct": 10,
        }
    )
    monitoring_frequency: str = "weekly"
    notify_roles: list[str] = Field(default_factory=lambda: ["partner", "analyst"])
    active: bool = True


class WatchlistConfigRead(BaseModel):
    id: uuid.UUID
    startup_id: uuid.UUID
    alert_thresholds_json: dict
    monitoring_frequency: str
    notify_roles: list[str]
    active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Portfolio Report
# ---------------------------------------------------------------------------

class PortfolioReportRequest(BaseModel):
    startup_ids: list[str] | None = None  # None = all portfolio companies


class PortfolioReportRead(BaseModel):
    report_text: str
    generated_at: datetime
    company_count: int
    # F02: true when the AI guard flagged the generation (report must be reviewed by a human)
    review_required: bool = False
