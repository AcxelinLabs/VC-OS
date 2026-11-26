from datetime import date, datetime

from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    text: str
    source_document_id: str | None = None


class KPIResponse(BaseModel):
    startup_id: str
    snapshot_date: date
    kpis: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class AnomalyResponse(BaseModel):
    id: str
    anomaly_type: str
    severity: str
    description: str
    metric_name: str
    expected_value: float | None
    actual_value: float | None
    detected_at: datetime

    model_config = {"from_attributes": True}


class RunwayScenarioResponse(BaseModel):
    name: str
    monthly_burn: float
    monthly_revenue_growth: float
    runway_months: float
    end_cash: float


class SnapshotResponse(BaseModel):
    id: str
    startup_id: str
    snapshot_date: date
    arr: float | None
    mrr: float | None
    burn_rate: float | None
    runway_months: float | None
    cash_on_hand: float | None
    cac: float | None
    ltv: float | None
    ltv_cac_ratio: float | None
    gross_margin: float | None
    net_revenue_retention: float | None
    churn_rate: float | None
    burn_multiple: float | None
    headcount: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SnapshotListResponse(BaseModel):
    items: list[SnapshotResponse]
    total: int
