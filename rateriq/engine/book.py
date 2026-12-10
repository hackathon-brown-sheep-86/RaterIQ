"""Book Rating worksheet (Section 14): rating-table based expected claims."""

from __future__ import annotations

from rateriq.engine.formulas import div, mul
from rateriq.models import BookRatingResult, ReferenceData, RiskInput


def rate_book(risk: RiskInput, reference: ReferenceData) -> BookRatingResult:
    trade_base_rate = reference.trade_rates.lookup(risk.trade_code)
    territory_factor = reference.territory_factors.lookup(risk.coverage_territory)
    limit_factor = reference.limit_factors.lookup(risk.limit_of_indemnity)
    deductible_factor = reference.deductible_factors.lookup(risk.deductible)
    risk_management_factor = reference.risk_factors.lookup(risk.risk_quality)

    adjusted_book_rate = mul(  # =PRODUCT(B5:B9)
        trade_base_rate, territory_factor, limit_factor, deductible_factor, risk_management_factor
    )
    turnover = risk.annual_turnover or 0.0
    return BookRatingResult(
        trade_base_rate=trade_base_rate,
        territory_factor=territory_factor,
        limit_factor=limit_factor,
        deductible_factor=deductible_factor,
        risk_management_factor=risk_management_factor,
        adjusted_book_rate=adjusted_book_rate,
        annual_turnover=turnover,
        expected_claims=div(mul(adjusted_book_rate, turnover), 1000),  # =B11*B12/1000
    )
