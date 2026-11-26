"""Evaluates portfolio KPIs against thresholds and produces alerts."""

from __future__ import annotations

import re

_DEFAULT_THRESHOLDS = {
    "runway_months": 6,
    "burn_multiple": 5,
    "churn_rate_pct": 10,
    "arr_decline_pct": 15,
}

# Keywords that may indicate an executive departure
_EXEC_DEPARTURE_KEYWORDS = [
    "resigned",
    "stepped down",
    "departure",
    "left the company",
    "no longer with",
    "transition",
    "interim ceo",
    "interim cto",
    "interim cfo",
    "replaced",
    "terminated",
]


class AlertEngine:
    """Stateless engine that evaluates KPIs and returns alert dicts."""

    def evaluate_alerts(
        self,
        kpis: dict,
        previous_kpis: dict | None = None,
        thresholds: dict | None = None,
    ) -> list[dict]:
        """Return a list of alert dicts for any triggered conditions.

        Each alert dict contains:
            alert_type, severity, title, description, metric_name,
            threshold_value, actual_value
        """
        t = {**_DEFAULT_THRESHOLDS, **(thresholds or {})}
        alerts: list[dict] = []

        # 1. Runway critical
        runway = kpis.get("runway_months")
        if runway is not None and runway < t["runway_months"]:
            severity = "critical" if runway < 3 else "high"
            alerts.append({
                "alert_type": "runway_critical",
                "severity": severity,
                "title": f"Runway below {t['runway_months']} months",
                "description": (
                    f"Current runway is {runway:.1f} months, "
                    f"below the threshold of {t['runway_months']} months."
                ),
                "metric_name": "runway_months",
                "threshold_value": t["runway_months"],
                "actual_value": runway,
            })

        # 2. Burn multiple exceeded
        burn_multiple = kpis.get("burn_multiple")
        if burn_multiple is not None and burn_multiple > t["burn_multiple"]:
            severity = "critical" if burn_multiple > 10 else "high"
            alerts.append({
                "alert_type": "burn_exceeded",
                "severity": severity,
                "title": f"Burn multiple exceeds {t['burn_multiple']}x",
                "description": (
                    f"Burn multiple is {burn_multiple:.1f}x, "
                    f"exceeding the threshold of {t['burn_multiple']}x."
                ),
                "metric_name": "burn_multiple",
                "threshold_value": t["burn_multiple"],
                "actual_value": burn_multiple,
            })

        # 3. Churn rate exceeded
        churn = kpis.get("churn_rate_pct")
        if churn is not None and churn > t["churn_rate_pct"]:
            severity = "high" if churn > 20 else "medium"
            alerts.append({
                "alert_type": "negative_signal",
                "severity": severity,
                "title": f"Churn rate above {t['churn_rate_pct']}%",
                "description": (
                    f"Monthly churn rate is {churn:.1f}%, "
                    f"above the threshold of {t['churn_rate_pct']}%."
                ),
                "metric_name": "churn_rate_pct",
                "threshold_value": t["churn_rate_pct"],
                "actual_value": churn,
            })

        # 4. ARR decline (requires previous KPIs)
        if previous_kpis:
            prev_arr = previous_kpis.get("arr")
            cur_arr = kpis.get("arr")
            if prev_arr and cur_arr and prev_arr > 0:
                decline_pct = ((prev_arr - cur_arr) / prev_arr) * 100
                if decline_pct > t["arr_decline_pct"]:
                    alerts.append({
                        "alert_type": "missed_target",
                        "severity": "high",
                        "title": f"ARR declined {decline_pct:.1f}%",
                        "description": (
                            f"ARR dropped from {prev_arr:,.0f} to {cur_arr:,.0f}, "
                            f"a {decline_pct:.1f}% decline exceeding the "
                            f"{t['arr_decline_pct']}% threshold."
                        ),
                        "metric_name": "arr",
                        "threshold_value": t["arr_decline_pct"],
                        "actual_value": decline_pct,
                    })

        return alerts

    @staticmethod
    def detect_exec_departure(
        current_text: str,
        previous_text: str,
    ) -> dict | None:
        """Return an alert dict if executive departure language is detected
        in *current_text* but not in *previous_text*.

        Returns ``None`` when no departure signal is found.
        """
        current_lower = current_text.lower()
        previous_lower = previous_text.lower()

        for keyword in _EXEC_DEPARTURE_KEYWORDS:
            if keyword in current_lower and keyword not in previous_lower:
                # Find the sentence containing the keyword for context
                sentences = re.split(r'[.!?]+', current_text)
                context = ""
                for sentence in sentences:
                    if keyword in sentence.lower():
                        context = sentence.strip()
                        break

                return {
                    "alert_type": "exec_departure",
                    "severity": "high",
                    "title": "Potential executive departure detected",
                    "description": (
                        f"Detected keyword '{keyword}' in recent update. "
                        f"Context: {context[:200]}"
                    ),
                    "metric_name": None,
                    "threshold_value": None,
                    "actual_value": None,
                }

        return None
