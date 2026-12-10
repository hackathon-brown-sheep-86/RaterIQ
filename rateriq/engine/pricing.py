"""Pricing Engine worksheet (Section 15): credibility blend, loadings and the quoted premium."""

from __future__ import annotations

from rateriq.engine.formulas import add, div, iferror, loadings_below_100_percent, mul
from rateriq.models import BookRatingResult, ExperienceRatingResult, PricingResult, RiskInput


def price(
    book: BookRatingResult, experience: ExperienceRatingResult, risk: RiskInput, quote_valid: bool
) -> PricingResult:
    book_claims = book.expected_claims  # B5 ='Book Rating'!B14
    experience_claims = experience.expected_claims  # B6 ='Experience Rating'!B11
    book_credibility = risk.book_credibility  # B8 ='Risk Input'!B29
    experience_credibility = risk.experience_credibility or 0.0  # B9 ='Risk Input'!B28
    blended = add(mul(book_claims, book_credibility), mul(experience_claims, experience_credibility))  # B11
    expense_ratio = risk.expense_ratio or 0.0  # B13
    profit_ratio = risk.target_profit_ratio or 0.0  # B14
    # Loadings of 100% or more leave no premium base, so the technical premium is 0 rather than
    # negative (the loadings validation check fails in that case). The sum is rounded first so float
    # noise (22.4% + 77.6% = 0.9999999999999999) cannot divide blended claims into a huge premium.
    loadings_ok = loadings_below_100_percent(expense_ratio, profit_ratio)
    technical = iferror(div(blended, 1 - expense_ratio - profit_ratio)) if loadings_ok else 0.0  # B16
    adjustment = risk.underwriter_adjustment or 0.0  # B18
    final = technical * (1 + adjustment)  # B20
    return PricingResult(
        book_expected_claims=book_claims,
        experience_expected_claims=experience_claims,
        book_credibility=book_credibility,
        experience_credibility=experience_credibility,
        blended_expected_claims=blended,
        expense_ratio=expense_ratio,
        profit_ratio=profit_ratio,
        technical_premium=technical,
        underwriter_adjustment=adjustment,
        final_quoted_premium=final,
        expected_loss_ratio=iferror(div(blended, final)),  # B22
        premium_rate=iferror(mul(div(final, risk.annual_turnover), 1000)),  # B23
        quote_valid=quote_valid,
    )
