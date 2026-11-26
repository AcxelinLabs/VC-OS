import pytest

from app.core.financial_parser import FinancialParser, ParsedFinancials, normalize_currency_string
from shared.llm.guard import GuardBlocked, GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_ollama


class TestNormalizeCurrency:
    def test_million(self):
        assert normalize_currency_string("$2.4M") == 2_400_000.0

    def test_thousand(self):
        assert normalize_currency_string("180K") == 180_000.0

    def test_billion(self):
        assert normalize_currency_string("1.2B") == 1_200_000_000.0

    def test_plain_number(self):
        assert normalize_currency_string("500000") == 500_000.0

    def test_with_commas(self):
        assert normalize_currency_string("$1,200,000") == 1_200_000.0

    def test_invalid_returns_none(self):
        assert normalize_currency_string("N/A") is None

    def test_empty_returns_none(self):
        assert normalize_currency_string("") is None

    def test_none_returns_none(self):
        assert normalize_currency_string(None) is None

    @pytest.mark.parametrize("text, value", [
        ("2.4 million", 2_400_000.0), ("$1.2bn", 1_200_000_000.0), ("€350k", 350_000.0),
        ("USD 75,000", 75_000.0), ("3 thousand", 3_000.0), ("12 apples", None),
    ])
    def test_written_units(self, text, value):
        assert normalize_currency_string(text) == value


class TestFinancialParser:
    def test_parse_live_extracts_stated_metrics(self):
        """LIVE: real router (EXTRACTION → local Ollama llama3.2) behind the real guard."""
        from shared.testing_live import require_paid_api
        require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
        require_ollama("llama3.2")
        text = ("Q1 2024 board update. ARR reached $2.4M and monthly burn was $180K. "
                "Cash on hand is $3.6M. We have 22 employees.")
        result = FinancialParser().parse(text, live_guard(purpose="test"))
        assert isinstance(result, ParsedFinancials)
        assert result.arr == pytest.approx(2_400_000, rel=0.01)
        assert result.burn_rate == pytest.approx(180_000, rel=0.01)
        assert result.headcount == 22

    def test_currency_strings_from_the_model_are_normalised(self):
        """Scripted output only to pin the normalisation rule ("$2.4M" → 2_400_000)."""
        guard, _ = make_guard('{"arr": "$2.4M", "burn_rate": "180K"}')
        result = FinancialParser().parse("Financial text", guard)
        assert (result.arr, result.burn_rate) == (2_400_000.0, 180_000.0)

    def test_failure_path_invalid_output_twice_raises(self):
        """Scripted failure path only — the old code returned an EMPTY snapshot here."""
        guard, _ = make_guard("Sorry, I can't parse this.", '{"churn_rate_pct": 400}')
        with pytest.raises(GuardOutputInvalid):
            FinancialParser().parse("Some text", guard)

    def test_document_with_bank_account_number_is_blocked(self):
        guard, router = make_guard("{}")
        with pytest.raises(GuardBlocked):
            FinancialParser().parse("Wire to account number: 12345678901", guard)
        assert router.calls == []
