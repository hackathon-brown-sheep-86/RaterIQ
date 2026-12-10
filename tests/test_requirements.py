"""Section 20 - validation and testing requirements, one test per requirement."""

from __future__ import annotations

import re
from datetime import date

import pytest

from rateriq.data import load_default_claims_history
from rateriq.engine import SCENARIOS, rate, rate_workbook
from rateriq.models import RiskInput, WorkbookInputs
from rateriq.web.forms import risk_input_values

DEFAULT_CLAIMS = load_default_claims_history()


def _scaled_claims(factor: float, years: set[int] | None = None):
    return tuple(
        claim.model_copy(
            update={
                "paid_claims": claim.paid_claims * factor,
                "outstanding_claims": claim.outstanding_claims * factor,
                "large_claims": claim.large_claims * factor,
            }
        )
        if years is None or claim.policy_year in years
        else claim
        for claim in DEFAULT_CLAIMS
    )


def test_changing_trade_code_updates_book_premium(rate_with):
    manufacturing = rate_with(trade_code="T004")
    construction = rate_with(trade_code="T005")
    assert construction.book.expected_claims > manufacturing.book.expected_claims
    assert construction.pricing.final_quoted_premium > manufacturing.pricing.final_quoted_premium
    assert construction.experience == manufacturing.experience


def test_increasing_deductible_reduces_book_premium(rate_with, reference):
    deductibles = sorted(float(key) for key in reference.deductible_factors.keys)
    book_claims = [rate_with(deductible=amount).book.expected_claims for amount in deductibles]
    assert all(higher < lower for lower, higher in zip(book_claims, book_claims[1:]))


def test_increasing_limit_increases_book_premium(rate_with, reference):
    limits = sorted(float(key) for key in reference.limit_factors.keys)
    book_claims = [rate_with(limit_of_indemnity=limit).book.expected_claims for limit in limits]
    assert all(higher > lower for lower, higher in zip(book_claims, book_claims[1:]))


@pytest.mark.parametrize("years", [None, {2023}, {2026}], ids=["all-years", "2023-only", "2026-only"])
def test_increasing_historical_claims_increases_experience_claims(rate_with, years):
    base = rate_with()
    worse = rate_with(claims=_scaled_claims(1.25, years))
    assert worse.experience.expected_claims > base.experience.expected_claims
    assert worse.book == base.book


def test_changing_credibility_changes_blended_claims(rate_with):
    blended = {z: rate_with(experience_credibility=z).pricing for z in (0.0, 0.4, 0.6, 1.0)}
    assert blended[0.4].blended_expected_claims != pytest.approx(blended[0.6].blended_expected_claims)
    assert blended[0.0].blended_expected_claims == pytest.approx(blended[0.0].book_expected_claims)
    assert blended[1.0].blended_expected_claims == pytest.approx(blended[1.0].experience_expected_claims)


def test_scenarios_recalculate_independently(reference):
    inputs = WorkbookInputs()
    results = {scenario.key: scenario for scenario in rate_workbook(inputs, reference).scenarios}
    base = rate(inputs, reference)
    assert len(results) == 8
    assert results["base"].quoted_premium == pytest.approx(base.pricing.final_quoted_premium)

    for definition in SCENARIOS:
        case = definition.build(inputs, reference)
        standalone = rate(case.inputs, case.reference).pricing  # re-rated on its own
        result = results[definition.key]
        assert result.quoted_premium == pytest.approx(standalone.final_quoted_premium)
        assert result.premium_difference == pytest.approx(standalone.final_quoted_premium - base.pricing.final_quoted_premium)
        if definition.component == "Book":
            assert result.experience_expected_claims == pytest.approx(base.pricing.experience_expected_claims)
            assert result.book_expected_claims != pytest.approx(base.pricing.book_expected_claims)
        elif definition.component == "Experience":
            assert result.book_expected_claims == pytest.approx(base.pricing.book_expected_claims)
            assert result.experience_expected_claims != pytest.approx(base.pricing.experience_expected_claims)

    assert inputs == WorkbookInputs()  # scenarios never mutate the base inputs
    assert "Average → Good" in results["improved_risk_management"].change
    assert "Average → Poor" in results["poor_risk_management"].change


def _shown_premium(html: str, label: str) -> str:
    match = re.search(rf"{label}.*?(£[\d,]+\.\d\d)", html, re.S)
    assert match, f"{label} not found"
    return match.group(1)


def test_dashboard_and_quote_summary_match_pricing_engine(client):
    form = risk_input_values(RiskInput())
    form.update(trade_code="T009", underwriter_adjustment="7.5", experience_credibility="35")
    assert client.post("/sheets/risk-input", data=form).status_code == 200

    engine = client.get("/sheets/pricing-engine").text
    final = _shown_premium(engine, "Final Quoted Premium</td>")
    technical = _shown_premium(engine, "Technical Premium</td>")
    dashboard = client.get("/sheets/dashboard").text
    quote = client.get("/sheets/quote-summary").text
    assert _shown_premium(dashboard, "Final Quoted Premium</div>") == final
    assert _shown_premium(dashboard, "Technical Premium</div>") == technical
    assert _shown_premium(quote, "Final quoted premium</td>") == final
    assert _shown_premium(quote, "Technical premium</td>") == technical


@pytest.mark.parametrize(
    ("changes", "failed_check"),
    [
        ({"trade_code": "T999"}, "trade_code"),
        ({"territory": "Atlantis"}, "territory"),
        ({"coverage_territory": "Mars"}, "coverage_territory"),
        ({"limit_of_indemnity": 3_000_000}, "limit_of_indemnity"),
        ({"deductible": 7_500}, "deductible"),
        ({"risk_quality": "Superb"}, "risk_quality"),
        ({"annual_turnover": 0}, "annual_turnover"),
        ({"experience_credibility": 1.2}, "experience_credibility"),
        ({"expense_ratio": 0.60, "target_profit_ratio": 0.40}, "loadings"),
        ({"underwriter_adjustment": 0.9}, "underwriter_adjustment"),
        ({"customer_name": ""}, "customer_name"),
        ({"product": "Motor"}, "product"),
        ({"policy_end_date": date(2026, 12, 31)}, "policy_period"),
        ({"rating_year": 2026}, "rating_year"),
    ],
)
def test_invalid_risk_input_prevents_valid_quote(rate_with, changes, failed_check):
    result = rate_with(**changes)
    assert not result.pricing.quote_valid
    assert failed_check in {check.code for check in result.validation.errors}


@pytest.mark.parametrize(
    ("row_changes", "failed_check"),
    [
        ({"large_claims": 50_000}, "large_claims"),
        ({"paid_claims": -1}, "claims_amounts"),
        ({"annual_turnover": 0}, "historical_turnover"),
        ({"policy_year": 2022}, "claims_years"),
        ({"policy_year": 2003}, "claims_window"),  # typo for 2023 - would inflate claims over 24 years
    ],
)
def test_invalid_claims_history_prevents_valid_quote(rate_with, row_changes, failed_check):
    claims = list(DEFAULT_CLAIMS)
    claims[1] = claims[1].model_copy(update=row_changes)
    result = rate_with(claims=tuple(claims))
    assert not result.pricing.quote_valid
    assert failed_check in {check.code for check in result.validation.errors}


def test_large_claims_equal_to_incurred_in_pence_are_valid(rate_with):
    # 10,405.81 + 90,406.26 evaluates to 100,812.06999... in floating point.
    claims = list(DEFAULT_CLAIMS)
    claims[1] = claims[1].model_copy(
        update={"paid_claims": 10_405.81, "outstanding_claims": 90_406.26, "large_claims": 100_812.07}
    )
    assert rate_with(claims=tuple(claims)).pricing.quote_valid
