"""Computes a composite health score for a portfolio company from its KPIs."""

from __future__ import annotations

# Dimension weights
_WEIGHTS = {
    "financial_health": 0.35,
    "growth_trajectory": 0.30,
    "team_stability": 0.15,
    "market_position": 0.20,
}


class HealthScorer:
    """Stateless scorer — instantiate once and reuse."""

    # --------------------------------------------------------------------- #
    # Public API
    # --------------------------------------------------------------------- #

    def compute_health_score(
        self,
        kpis: dict,
        previous_kpis: dict | None = None,
    ) -> tuple[float, dict]:
        """Return (overall_score, dimension_scores) where each value is 0-100."""

        dimensions: dict[str, float] = {
            "financial_health": self._score_financial_health(kpis),
            "growth_trajectory": self._score_growth_trajectory(kpis, previous_kpis),
            "team_stability": self._score_team_stability(kpis, previous_kpis),
            "market_position": self._score_market_position(kpis),
        }

        overall = sum(
            dimensions[dim] * weight for dim, weight in _WEIGHTS.items()
        )
        overall = round(max(0.0, min(100.0, overall)), 2)

        return overall, dimensions

    # --------------------------------------------------------------------- #
    # Dimension helpers
    # --------------------------------------------------------------------- #

    @staticmethod
    def _score_financial_health(kpis: dict) -> float:
        """Score based on runway, burn_rate, gross_margin."""
        scores: list[float] = []

        runway = kpis.get("runway_months")
        if runway is not None:
            if runway >= 18:
                scores.append(100)
            elif runway >= 12:
                scores.append(80)
            elif runway >= 6:
                scores.append(50)
            elif runway >= 3:
                scores.append(25)
            else:
                scores.append(10)

        burn_rate = kpis.get("burn_rate")
        if burn_rate is not None:
            # Lower burn relative to revenue is healthier
            arr = kpis.get("arr", 0)
            if arr and burn_rate > 0:
                burn_ratio = (burn_rate * 12) / arr  # annualized burn / ARR
                if burn_ratio <= 0.5:
                    scores.append(100)
                elif burn_ratio <= 1.0:
                    scores.append(75)
                elif burn_ratio <= 2.0:
                    scores.append(50)
                else:
                    scores.append(25)

        gross_margin = kpis.get("gross_margin")
        if gross_margin is not None:
            if gross_margin >= 80:
                scores.append(100)
            elif gross_margin >= 60:
                scores.append(80)
            elif gross_margin >= 40:
                scores.append(55)
            else:
                scores.append(30)

        return round(sum(scores) / len(scores), 2) if scores else 50.0

    @staticmethod
    def _score_growth_trajectory(kpis: dict, previous_kpis: dict | None) -> float:
        """Score based on ARR growth, MRR growth, new customers."""
        scores: list[float] = []

        if previous_kpis:
            prev_arr = previous_kpis.get("arr")
            cur_arr = kpis.get("arr")
            if prev_arr and cur_arr and prev_arr > 0:
                growth_pct = ((cur_arr - prev_arr) / prev_arr) * 100
                if growth_pct >= 100:
                    scores.append(100)
                elif growth_pct >= 50:
                    scores.append(85)
                elif growth_pct >= 20:
                    scores.append(70)
                elif growth_pct >= 0:
                    scores.append(50)
                else:
                    scores.append(max(0, 50 + growth_pct))  # declining

            prev_mrr = previous_kpis.get("mrr")
            cur_mrr = kpis.get("mrr")
            if prev_mrr and cur_mrr and prev_mrr > 0:
                mrr_growth = ((cur_mrr - prev_mrr) / prev_mrr) * 100
                if mrr_growth >= 15:
                    scores.append(100)
                elif mrr_growth >= 8:
                    scores.append(80)
                elif mrr_growth >= 0:
                    scores.append(55)
                else:
                    scores.append(max(0, 50 + mrr_growth * 2))

        new_customers = kpis.get("new_customers")
        if new_customers is not None:
            if new_customers >= 50:
                scores.append(100)
            elif new_customers >= 20:
                scores.append(80)
            elif new_customers >= 5:
                scores.append(60)
            elif new_customers >= 1:
                scores.append(40)
            else:
                scores.append(20)

        return round(sum(scores) / len(scores), 2) if scores else 50.0

    @staticmethod
    def _score_team_stability(kpis: dict, previous_kpis: dict | None) -> float:
        """Score based on headcount_change, exec_retention. Default 80 if unknown."""
        scores: list[float] = []

        if previous_kpis:
            prev_headcount = previous_kpis.get("headcount")
            cur_headcount = kpis.get("headcount")
            if prev_headcount and cur_headcount and prev_headcount > 0:
                change_pct = ((cur_headcount - prev_headcount) / prev_headcount) * 100
                if -5 <= change_pct <= 20:
                    scores.append(90)
                elif change_pct > 20:
                    scores.append(70)  # hyper-growth can be destabilizing
                elif change_pct >= -15:
                    scores.append(55)
                else:
                    scores.append(30)  # large layoffs

        exec_retention = kpis.get("exec_retention")
        if exec_retention is not None:
            scores.append(min(100, max(0, exec_retention)))

        return round(sum(scores) / len(scores), 2) if scores else 80.0

    @staticmethod
    def _score_market_position(kpis: dict) -> float:
        """Score based on competitive_rank, NRR, LTV/CAC."""
        scores: list[float] = []

        nrr = kpis.get("net_revenue_retention") or kpis.get("nrr")
        if nrr is not None:
            if nrr >= 130:
                scores.append(100)
            elif nrr >= 110:
                scores.append(85)
            elif nrr >= 100:
                scores.append(70)
            elif nrr >= 85:
                scores.append(50)
            else:
                scores.append(30)

        ltv_cac = kpis.get("ltv_cac") or kpis.get("ltv_cac_ratio")
        if ltv_cac is not None:
            if ltv_cac >= 5:
                scores.append(100)
            elif ltv_cac >= 3:
                scores.append(80)
            elif ltv_cac >= 1:
                scores.append(55)
            else:
                scores.append(25)

        competitive_rank = kpis.get("competitive_rank")
        if competitive_rank is not None:
            if competitive_rank == 1:
                scores.append(100)
            elif competitive_rank <= 3:
                scores.append(75)
            elif competitive_rank <= 5:
                scores.append(55)
            else:
                scores.append(35)

        return round(sum(scores) / len(scores), 2) if scores else 50.0
