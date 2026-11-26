from dataclasses import dataclass


@dataclass
class AnomalyResult:
    anomaly_type: str
    severity: str
    description: str
    metric_name: str
    expected_value: float | None
    actual_value: float | None


class AnomalyDetector:
    RUNWAY_CRITICAL_MONTHS = 6
    BURN_SPIKE_THRESHOLD = 0.25
    REVENUE_CLIFF_THRESHOLD = 0.15
    CAC_JUMP_THRESHOLD = 0.30
    CHURN_SPIKE_THRESHOLD = 5.0  # percentage points

    def detect(
        self,
        current_kpis: dict,
        previous_kpis: dict | None = None,
    ) -> list[AnomalyResult]:
        anomalies: list[AnomalyResult] = []

        # 1. Runway critical
        runway = current_kpis.get("runway_months")
        if runway is not None and runway < self.RUNWAY_CRITICAL_MONTHS:
            anomalies.append(
                AnomalyResult(
                    anomaly_type="runway_critical",
                    severity="critical",
                    description=f"Runway is {runway:.1f} months (below {self.RUNWAY_CRITICAL_MONTHS} threshold)",
                    metric_name="runway_months",
                    expected_value=float(self.RUNWAY_CRITICAL_MONTHS),
                    actual_value=runway,
                )
            )

        if previous_kpis:
            # 2. Burn spike
            prev_burn = previous_kpis.get("burn_rate")
            curr_burn = current_kpis.get("burn_rate")
            if prev_burn and curr_burn and prev_burn > 0:
                change = (curr_burn - prev_burn) / prev_burn
                if change > self.BURN_SPIKE_THRESHOLD:
                    anomalies.append(
                        AnomalyResult(
                            anomaly_type="burn_spike",
                            severity="high",
                            description=f"Burn rate increased {change:.0%} vs previous period",
                            metric_name="burn_rate",
                            expected_value=prev_burn,
                            actual_value=curr_burn,
                        )
                    )

            # 3. Revenue cliff
            prev_arr = previous_kpis.get("arr")
            curr_arr = current_kpis.get("arr")
            if prev_arr and curr_arr and prev_arr > 0:
                change = (prev_arr - curr_arr) / prev_arr
                if change > self.REVENUE_CLIFF_THRESHOLD:
                    anomalies.append(
                        AnomalyResult(
                            anomaly_type="revenue_cliff",
                            severity="high",
                            description=f"ARR dropped {change:.0%} vs previous period",
                            metric_name="arr",
                            expected_value=prev_arr,
                            actual_value=curr_arr,
                        )
                    )

            # 4. CAC jump
            prev_cac = previous_kpis.get("cac")
            curr_cac = current_kpis.get("cac")
            if prev_cac and curr_cac and prev_cac > 0:
                change = (curr_cac - prev_cac) / prev_cac
                if change > self.CAC_JUMP_THRESHOLD:
                    anomalies.append(
                        AnomalyResult(
                            anomaly_type="cac_jump",
                            severity="medium",
                            description=f"CAC increased {change:.0%} vs previous period",
                            metric_name="cac",
                            expected_value=prev_cac,
                            actual_value=curr_cac,
                        )
                    )

            # 5. Churn spike
            prev_churn = previous_kpis.get("churn_rate_pct")
            curr_churn = current_kpis.get("churn_rate_pct")
            if prev_churn is not None and curr_churn is not None:
                diff = curr_churn - prev_churn
                if diff > self.CHURN_SPIKE_THRESHOLD:
                    anomalies.append(
                        AnomalyResult(
                            anomaly_type="churn_spike",
                            severity="medium",
                            description=f"Churn rate increased {diff:.1f}pp vs previous period",
                            metric_name="churn_rate_pct",
                            expected_value=prev_churn,
                            actual_value=curr_churn,
                        )
                    )

        return anomalies
