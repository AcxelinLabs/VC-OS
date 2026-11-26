import pytest

from app.core.financial_parser import ParsedFinancials
from app.core.kpi_extractor import KPIExtractor


@pytest.fixture
def extractor():
    return KPIExtractor()


class TestKPIExtractor:
    def test_ltv_cac_ratio_computed(self, extractor):
        parsed = ParsedFinancials(ltv=100_000, cac=8_500)
        result = extractor.compute_derived_kpis(parsed)
        assert abs(result["ltv_cac_ratio"] - 11.76) < 0.01

    def test_runway_months_computed(self, extractor):
        parsed = ParsedFinancials(cash_on_hand=1_800_000, burn_rate=180_000)
        result = extractor.compute_derived_kpis(parsed)
        assert result["runway_months"] == 10.0

    def test_burn_multiple_computed(self, extractor):
        parsed = ParsedFinancials(burn_rate=180_000)
        result = extractor.compute_derived_kpis(parsed, new_arr_added=50_000)
        assert result["burn_multiple"] == 3.6

    def test_ltv_cac_ratio_none_when_cac_zero(self, extractor):
        parsed = ParsedFinancials(ltv=100_000, cac=0)
        result = extractor.compute_derived_kpis(parsed)
        assert result["ltv_cac_ratio"] is None

    def test_runway_none_when_burn_zero(self, extractor):
        parsed = ParsedFinancials(cash_on_hand=1_000_000, burn_rate=0)
        result = extractor.compute_derived_kpis(parsed)
        assert result["runway_months"] is None

    def test_burn_multiple_none_when_no_new_arr(self, extractor):
        parsed = ParsedFinancials(burn_rate=180_000)
        result = extractor.compute_derived_kpis(parsed)
        assert result["burn_multiple"] is None

    def test_normalize_kpis_returns_dict(self, extractor):
        parsed = ParsedFinancials(arr=2_400_000, mrr=200_000, burn_rate=180_000)
        derived = {"ltv_cac_ratio": 11.76, "runway_months": 10.0, "burn_multiple": None}
        result = extractor.normalize_kpis(parsed, derived)
        assert isinstance(result, dict)
        assert result["arr"] == 2_400_000
        assert result["ltv_cac_ratio"] == 11.76
