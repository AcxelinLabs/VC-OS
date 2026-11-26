from .financial_parser import ParsedFinancials


class KPIExtractor:
    def compute_derived_kpis(
        self,
        parsed: ParsedFinancials,
        new_arr_added: float | None = None,
    ) -> dict:
        result: dict = {}

        # LTV:CAC ratio
        if parsed.ltv and parsed.cac and parsed.cac > 0:
            result["ltv_cac_ratio"] = round(parsed.ltv / parsed.cac, 2)
        else:
            result["ltv_cac_ratio"] = None

        # Runway months
        if parsed.cash_on_hand and parsed.burn_rate and parsed.burn_rate > 0:
            result["runway_months"] = round(parsed.cash_on_hand / parsed.burn_rate, 1)
        else:
            result["runway_months"] = None

        # Burn multiple
        if parsed.burn_rate and new_arr_added and new_arr_added > 0:
            result["burn_multiple"] = round(parsed.burn_rate / new_arr_added, 2)
        else:
            result["burn_multiple"] = None

        return result

    def normalize_kpis(self, parsed: ParsedFinancials, derived: dict) -> dict:
        """Merge parsed + derived into a clean dict."""
        kpis = {
            "arr": parsed.arr,
            "mrr": parsed.mrr,
            "burn_rate": parsed.burn_rate,
            "cash_on_hand": parsed.cash_on_hand,
            "cac": parsed.cac,
            "ltv": parsed.ltv,
            "gross_margin_pct": parsed.gross_margin_pct,
            "net_revenue_retention": parsed.net_revenue_retention,
            "churn_rate_pct": parsed.churn_rate_pct,
            "headcount": parsed.headcount,
            "period": parsed.period,
        }
        kpis.update(derived)
        return kpis
