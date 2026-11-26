from dataclasses import dataclass


@dataclass
class RunwayScenario:
    name: str
    monthly_burn: float
    monthly_revenue_growth: float
    runway_months: float
    end_cash: float


class ScenarioAnalyzer:
    MAX_MONTHS = 36

    def analyze_runway(
        self,
        cash_on_hand: float,
        current_burn: float,
        current_arr: float | None = None,
    ) -> list[RunwayScenario]:
        if cash_on_hand <= 0 or current_burn <= 0:
            return []

        scenarios: list[RunwayScenario] = []

        # Base: current burn, no revenue growth
        base_months, base_end = self._simulate(cash_on_hand, current_burn, 0.0, current_arr)
        scenarios.append(
            RunwayScenario(
                name="base",
                monthly_burn=current_burn,
                monthly_revenue_growth=0.0,
                runway_months=base_months,
                end_cash=base_end,
            )
        )

        # Optimistic: 15% cost cut, 10% monthly ARR growth
        opt_burn = current_burn * 0.85
        opt_months, opt_end = self._simulate(cash_on_hand, opt_burn, 0.10, current_arr)
        scenarios.append(
            RunwayScenario(
                name="optimistic",
                monthly_burn=opt_burn,
                monthly_revenue_growth=0.10,
                runway_months=opt_months,
                end_cash=opt_end,
            )
        )

        # Pessimistic: 15% cost increase, 0% growth
        pes_burn = current_burn * 1.15
        pes_months, pes_end = self._simulate(cash_on_hand, pes_burn, 0.0, current_arr)
        scenarios.append(
            RunwayScenario(
                name="pessimistic",
                monthly_burn=pes_burn,
                monthly_revenue_growth=0.0,
                runway_months=pes_months,
                end_cash=pes_end,
            )
        )

        return scenarios

    def _simulate(
        self,
        cash: float,
        monthly_burn: float,
        arr_growth_rate: float,
        arr: float | None,
    ) -> tuple[float, float]:
        """Returns (months_until_zero_or_max, ending_cash)."""
        balance = cash
        monthly_revenue = (arr or 0.0) / 12.0
        for month in range(1, self.MAX_MONTHS + 1):
            net_burn = monthly_burn - monthly_revenue
            balance -= net_burn
            if balance <= 0:
                return float(month), 0.0
            monthly_revenue *= 1.0 + arr_growth_rate
        return float(self.MAX_MONTHS), balance
