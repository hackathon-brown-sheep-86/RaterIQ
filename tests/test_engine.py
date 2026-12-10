"""Golden values for the specification's demo case, derived independently from the spec formulas."""

from __future__ import annotations

from datetime import date
from statistics import mean

import pytest

# Demo claims (policy year 2023): paid 41,300 + outstanding 2,700, large 18,500, turnover 10.1m.
INCURRED_2023 = 41_300 + 2_700
LARGE_2023 = 18_500
TOTAL_HISTORICAL_TURNOVER = 9_400_000 + 10_100_000 + 10_700_000 + 11_300_000 + 11_800_000


def test_book_rating_demo_case(rate_with):
    book = rate_with().book
    # T004 3.20 x UK 1.00 x GBP 5m 1.00 x GBP 5k 1.00 x Average 1.00, on GBP 12m turnover.
    assert book.adjusted_book_rate == pytest.approx(3.20)
    assert book.expected_claims == pytest.approx(38_400.00)


def test_book_rate_is_product_of_all_factors(rate_with):
    book = rate_with(
        trade_code="T005", coverage_territory="EU", limit_of_indemnity=10_000_000, deductible=25_000, risk_quality="Good"
    ).book
    assert book.adjusted_book_rate == pytest.approx(5.80 * 1.12 * 1.23 * 0.83 * 0.90)
    assert book.expected_claims == pytest.approx(5.80 * 1.12 * 1.23 * 0.83 * 0.90 * 12_000)


def test_claims_history_derived_columns(rate_with):
    history = rate_with().claims_history
    row = history.rows[1]
    assert row.incurred_claims == INCURRED_2023
    assert row.claim_frequency == pytest.approx(9 / 10_100_000 * 1_000_000)
    assert row.average_claim_cost == pytest.approx(INCURRED_2023 / 9)
    # Large claims are a subset of incurred - never added on top.
    assert history.totals.incurred_claims == history.totals.paid_claims + history.totals.outstanding_claims


def test_claims_adjustment_trends_attritional_and_large_claims_separately(rate_with):
    row = rate_with().claims_adjustment.rows[1]
    assert (row.years_to_rating, row.development_age, row.development_factor) == (4, 48, 1.04)
    expected_ultimate = ((INCURRED_2023 - LARGE_2023) * 1.04**4 + LARGE_2023 * 1.06**4) * 1.04
    assert row.adjusted_ultimate == pytest.approx(expected_ultimate)
    assert row.adjusted_loss_rate == pytest.approx(expected_ultimate / 10_100_000 * 1000)


def test_overall_loss_rate_is_total_claims_over_total_turnover(rate_with):
    adjustment = rate_with().claims_adjustment
    total_ultimate = sum(row.adjusted_ultimate for row in adjustment.rows)
    assert adjustment.totals.historical_turnover == TOTAL_HISTORICAL_TURNOVER
    assert adjustment.totals.adjusted_loss_rate == pytest.approx(total_ultimate / TOTAL_HISTORICAL_TURNOVER * 1000)
    assert adjustment.totals.adjusted_loss_rate != pytest.approx(mean(r.adjusted_loss_rate for r in adjustment.rows))


def test_pricing_engine_demo_case(rate_with):
    pricing = rate_with().pricing
    assert pricing.experience_expected_claims == pytest.approx(43_515.36, abs=0.01)
    assert pricing.blended_expected_claims == pytest.approx(38_400 * 0.60 + 43_515.36 * 0.40, abs=0.01)
    assert pricing.technical_premium == pytest.approx(pricing.blended_expected_claims / (1 - 0.22 - 0.10))
    assert pricing.final_quoted_premium == pytest.approx(59_479.62, abs=0.01)
    assert pricing.expected_loss_ratio == pytest.approx(0.68)
    assert pricing.premium_rate == pytest.approx(59_479.62 / 12_000_000 * 1000, abs=1e-4)
    assert pricing.quote_valid


def test_underwriter_adjustment_loads_the_technical_premium(rate_with):
    pricing = rate_with(underwriter_adjustment=0.10).pricing
    assert pricing.final_quoted_premium == pytest.approx(pricing.technical_premium * 1.10)
    assert pricing.expected_loss_ratio == pytest.approx(0.68 / 1.10)


def test_loadings_of_100_percent_or_more_never_produce_a_negative_premium(rate_with):
    pricing = rate_with(expense_ratio=0.95, target_profit_ratio=0.10).pricing
    assert pricing.technical_premium == 0
    assert pricing.final_quoted_premium == 0
    assert not pricing.quote_valid


def test_loadings_totalling_exactly_100_percent_give_zero_not_float_noise(rate_with):
    # 1 - 0.7 - 0.3 is 5.6e-17 in floating point; it must not divide into a ~1e21 premium.
    pricing = rate_with(expense_ratio=0.70, target_profit_ratio=0.30).pricing
    assert pricing.technical_premium == 0
    assert not pricing.quote_valid
    # 22.4% + 77.6% entered as percentages sum to 0.9999999999999999 - still 100%.
    noisy = rate_with(expense_ratio=22.4 / 100, target_profit_ratio=77.6 / 100)
    assert noisy.pricing.technical_premium == 0
    assert "loadings" in {check.code for check in noisy.validation.errors}


def test_mature_years_beyond_the_development_table_are_fully_developed(rate_with):
    adjustment = rate_with(
        rating_year=2028, policy_start_date=date(2028, 1, 1), policy_end_date=date(2028, 12, 31)
    ).claims_adjustment
    oldest = adjustment.rows[0]  # 2022 is 72 months old in 2028
    assert (oldest.years_to_rating, oldest.development_age, oldest.development_factor) == (6, 60, 1.00)


def test_failed_lookup_propagates_na_until_iferror(rate_with):
    result = rate_with(trade_code="T999")
    assert result.book.trade_base_rate is None
    assert result.book.expected_claims is None  # #N/A flows through =B11*B12/1000
    assert result.pricing.blended_expected_claims is None
    assert result.pricing.technical_premium == 0  # caught by =IFERROR(B11/(1-B13-B14),0)
    assert not result.pricing.quote_valid
