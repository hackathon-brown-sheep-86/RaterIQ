"""Claims Adjustment worksheet (Section 12): trend and develop historical claims to the rating year."""

from __future__ import annotations

from rateriq.config import ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY
from rateriq.engine.formulas import add, compound, div, mul
from rateriq.models import (
    ClaimsAdjustmentResult,
    ClaimsAdjustmentRow,
    ClaimsAdjustmentTotals,
    ClaimsHistoryResult,
    ClaimsHistoryRow,
    RatingTable,
    ReferenceData,
)


def years_to_rating(rating_year: int | None, policy_year: int | None) -> int | None:
    """Column E ``=Rating Year - Policy Year``."""
    if rating_year is None or policy_year is None:
        return None
    return rating_year - policy_year


def development_age(years: int | None, development_table: RatingTable) -> int | None:
    """Column K ``=MIN(E*12, MAX(tblDevelopmentFactors[Age]))``.

    Claims older than the oldest age in the table are treated as fully developed, so the
    exact-match lookup in column L always finds a row once the claims are mature.
    """
    if years is None:
        return None
    months = years * 12
    oldest = max((int(key) for key in development_table.keys if isinstance(key, (int, float))), default=months)
    return min(months, oldest)


def _adjust_row(
    row: ClaimsHistoryRow,
    rating_year: int | None,
    attritional_rate: float | None,
    large_rate: float | None,
    development_table: RatingTable,
) -> ClaimsAdjustmentRow:
    attritional = row.incurred_claims - row.large_claims
    years = years_to_rating(rating_year, row.policy_year)
    inflated_attritional = compound(attritional, attritional_rate, years)
    inflated_large = compound(row.large_claims, large_rate, years)
    total_inflated = add(inflated_attritional, inflated_large)
    age = development_age(years, development_table)
    factor = development_table.lookup(age)
    adjusted_ultimate = mul(total_inflated, factor)
    return ClaimsAdjustmentRow(
        policy_year=row.policy_year,
        original_incurred=row.incurred_claims,
        large_claims=row.large_claims,
        attritional_claims=attritional,
        years_to_rating=years,
        attritional_inflation=attritional_rate,
        large_claims_inflation=large_rate,
        inflated_attritional=inflated_attritional,
        inflated_large=inflated_large,
        total_inflated=total_inflated,
        development_age=age,
        development_factor=factor,
        adjusted_ultimate=adjusted_ultimate,
        historical_turnover=row.annual_turnover,
        adjusted_loss_rate=mul(div(adjusted_ultimate, row.annual_turnover), 1000),
    )


def adjust_claims(
    history: ClaimsHistoryResult, rating_year: int | None, reference: ReferenceData
) -> ClaimsAdjustmentResult:
    attritional_rate = reference.inflation_rates.lookup(ATTRITIONAL_INFLATION_KEY)
    large_rate = reference.inflation_rates.lookup(LARGE_CLAIMS_INFLATION_KEY)
    rows = tuple(
        _adjust_row(row, rating_year, attritional_rate, large_rate, reference.development_factors)
        for row in history.rows
    )
    adjusted_ultimate = add(*(row.adjusted_ultimate for row in rows))
    historical_turnover = sum(row.historical_turnover for row in rows)
    totals = ClaimsAdjustmentTotals(
        original_incurred=sum(row.original_incurred for row in rows),
        large_claims=sum(row.large_claims for row in rows),
        attritional_claims=sum(row.attritional_claims for row in rows),
        inflated_attritional=add(*(row.inflated_attritional for row in rows)),
        inflated_large=add(*(row.inflated_large for row in rows)),
        total_inflated=add(*(row.total_inflated for row in rows)),
        adjusted_ultimate=adjusted_ultimate,
        historical_turnover=historical_turnover,
        # Overall rate = total claims / total historical turnover (not an average of row rates).
        adjusted_loss_rate=mul(div(adjusted_ultimate, historical_turnover), 1000),
    )
    return ClaimsAdjustmentResult(rows=rows, totals=totals)
