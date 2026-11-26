from shared.utils.logging import get_logger

logger = get_logger(__name__)

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class RedFlagReporter:
    """Aggregates risk signals from all analyzers into a prioritized list."""

    def aggregate_flags(
        self,
        contract_flags: list[dict] | None = None,
        compliance_gaps: dict | None = None,
        adverse_events: list[dict] | None = None,
        financial_anomalies: list[dict] | None = None,
    ) -> list[dict]:
        """Merge all risk signals into a single prioritized flag list.

        Args:
            contract_flags: Output from ContractAnalyzer.
            compliance_gaps: Output from ComplianceChecker.
            adverse_events: Output from AdverseEventDetector.
            financial_anomalies: Financial anomaly dicts (from financial service).

        Returns:
            Sorted list of risk flag dicts with keys:
            flag_type, severity, title, description, source, remediation.
        """
        flags: list[dict] = []

        if contract_flags:
            flags.extend(self._process_contract_flags(contract_flags))

        if compliance_gaps:
            flags.extend(self._process_compliance_gaps(compliance_gaps))

        if adverse_events:
            flags.extend(self._process_adverse_events(adverse_events))

        if financial_anomalies:
            flags.extend(self._process_financial_anomalies(financial_anomalies))

        # Sort by severity: critical > high > medium > low
        flags.sort(key=lambda f: SEVERITY_ORDER.get(f.get("severity", "low"), 3))

        return flags

    def _process_contract_flags(self, contract_flags: list[dict]) -> list[dict]:
        """Convert contract analysis results into risk flags."""
        flags = []
        for clause in contract_flags:
            if clause.get("present"):
                # Only flag present clauses if they have high/critical risk
                if clause.get("risk_level") in ("high", "critical"):
                    flags.append({
                        "flag_type": f"contract_{clause['clause_type']}",
                        "severity": clause["risk_level"],
                        "title": f"Contract concern: {clause['clause_type'].replace('_', ' ').title()}",
                        "description": clause.get("excerpt", "Clause requires review"),
                        "source": "contract_analysis",
                        "remediation": f"Review {clause['clause_type'].replace('_', ' ')} clause with legal counsel",
                    })
            else:
                # Missing clauses
                if clause["clause_type"] == "ip_assignment":
                    flags.append({
                        "flag_type": "ip_assignment_missing",
                        "severity": "high",
                        "title": "IP Assignment clause missing",
                        "description": "No intellectual property assignment clause found in the contract. "
                        "This is critical for ensuring the company owns its core IP.",
                        "source": "contract_analysis",
                        "remediation": "Require IP assignment agreement before investment",
                    })
                elif clause["clause_type"] == "data_privacy":
                    flags.append({
                        "flag_type": "privacy_gap",
                        "severity": "medium",
                        "title": "Data privacy clause missing",
                        "description": "No data privacy clause found in the contract.",
                        "source": "contract_analysis",
                        "remediation": "Add data privacy provisions to the agreement",
                    })
        return flags

    def _process_compliance_gaps(self, compliance_gaps: dict) -> list[dict]:
        """Convert compliance check results into risk flags."""
        flags = []
        for framework, result in compliance_gaps.items():
            status = result.get("status", "non_compliant")
            gaps = result.get("gaps", [])

            if status == "non_compliant" and gaps:
                severity = "high" if framework == "gdpr" else "medium"
                flags.append({
                    "flag_type": "privacy_gap" if framework == "gdpr" else f"{framework}_gap",
                    "severity": severity,
                    "title": f"{framework.upper()} compliance gaps identified",
                    "description": f"Non-compliant with {framework.upper()}. Gaps: {'; '.join(gaps[:3])}",
                    "source": "compliance_check",
                    "remediation": f"Address {framework.upper()} compliance gaps: {', '.join(gaps[:3])}",
                })
            elif status == "partial" and gaps:
                flags.append({
                    "flag_type": f"{framework}_gap",
                    "severity": "medium",
                    "title": f"{framework.upper()} partially compliant",
                    "description": f"Partial compliance with {framework.upper()}. Remaining gaps: {'; '.join(gaps[:3])}",
                    "source": "compliance_check",
                    "remediation": f"Complete {framework.upper()} compliance: {', '.join(gaps[:3])}",
                })
        return flags

    def _process_adverse_events(self, adverse_events: list[dict]) -> list[dict]:
        """Convert adverse event screening results into risk flags."""
        flags = []
        for event in adverse_events:
            event_type = event.get("event_type", "negative_press")
            flag_type_map = {
                "litigation": "litigation",
                "fraud": "litigation",
                "sanctions": "sanctions",
                "regulatory_action": "sanctions",
                "negative_press": "negative_press",
            }
            flags.append({
                "flag_type": flag_type_map.get(event_type, "negative_press"),
                "severity": event.get("severity", "medium"),
                "title": f"Adverse event: {event.get('entity_name', 'Unknown')} - {event_type.replace('_', ' ').title()}",
                "description": event.get("description", ""),
                "source": event.get("source_url", "adverse_event_screening"),
                "remediation": f"Investigate {event_type.replace('_', ' ')} finding for {event.get('entity_name', 'entity')}",
            })
        return flags

    def _process_financial_anomalies(self, financial_anomalies: list[dict]) -> list[dict]:
        """Convert financial anomalies into risk flags."""
        flags = []
        for anomaly in financial_anomalies:
            flags.append({
                "flag_type": "customer_concentration"
                if "concentration" in anomaly.get("description", "").lower()
                else "financial_anomaly",
                "severity": anomaly.get("severity", "medium"),
                "title": f"Financial anomaly: {anomaly.get('anomaly_type', 'unknown')}",
                "description": anomaly.get("description", ""),
                "source": "financial_analysis",
                "remediation": anomaly.get("remediation", "Review financial data"),
            })
        return flags
