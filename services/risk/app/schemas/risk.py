from datetime import datetime

from pydantic import BaseModel


class RiskAssessmentCreate(BaseModel):
    documents_text: list[str] = []
    cap_table_data: dict | None = None
    founder_names: list[str] = []


class ContractClause(BaseModel):
    clause_type: str
    present: bool
    excerpt: str | None = None
    risk_level: str  # low, medium, high, critical


class ContractAnalysisResult(BaseModel):
    clauses: list[ContractClause]
    missing_critical: list[str]


class ComplianceChecklistItem(BaseModel):
    framework: str  # gdpr, soc2, hipaa
    status: str  # compliant, partial, non_compliant, not_applicable
    gaps: list[str]


class RiskFlagRead(BaseModel):
    id: str
    flag_type: str
    severity: str
    title: str
    description: str
    source_document: str | None
    remediation: str | None
    resolved: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RiskAssessmentRead(BaseModel):
    id: str
    startup_id: str
    status: str
    overall_risk_level: str | None
    risk_flags_json: list
    compliance_checklist_json: dict | None
    contract_analysis_json: list | None
    assessed_by: str
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
