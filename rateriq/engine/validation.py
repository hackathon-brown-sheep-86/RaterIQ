"""Input validation checks.

The final quoted premium is only presented as VALID when every check passes (Sections 15
and 20). Checks never stop the calculation - like the workbook, values are still
calculated so the underwriter can see the effect of each input.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from rateriq.config import (
    CLAIMS_LOOKBACK_YEARS,
    MONEY_TOLERANCE,
    SUPPORTED_PRODUCTS,
    TRANSACTION_TYPES,
    UNDERWRITER_ADJUSTMENT_MAX,
    UNDERWRITER_ADJUSTMENT_MIN,
)
from rateriq.engine.formulas import loadings_below_100_percent
from rateriq.formatting import pct, uk_date
from rateriq.models import (
    ClaimsAdjustmentResult,
    ClaimYear,
    RatingTable,
    ReferenceData,
    ValidationCheck,
    ValidationReport,
    WorkbookInputs,
    normalise_key,
)


def _display(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):,}"
    if isinstance(value, (int, float)):
        return f"{value:,}"
    return str(value)


def _in_list(value: str, allowed: Iterable[str]) -> bool:
    target = normalise_key(value)
    return target is not None and any(normalise_key(option) == target for option in allowed)


def _years(claims: Iterable[ClaimYear]) -> str:
    return ", ".join(str(claim.policy_year) if claim.policy_year is not None else "(blank year)" for claim in claims)


class _Checklist:
    def __init__(self) -> None:
        self.checks: list[ValidationCheck] = []

    def add(self, code: str, description: str, location: str, passed: bool, failure: str) -> None:
        self.checks.append(
            ValidationCheck(
                code=code, description=description, location=location, passed=passed, message="OK" if passed else failure
            )
        )

    def lookup(self, code: str, label: str, location: str, value: object, table: RatingTable) -> None:
        shown = "is blank" if normalise_key(value) is None else f"'{_display(value)}' is not"
        self.add(code, f"{label} exists in {table.name}", location, table.contains(value), f"{label} {shown} in {table.name}.")


def _validate_risk_input(c: _Checklist, inputs: WorkbookInputs, reference: ReferenceData) -> None:
    risk = inputs.risk_input
    c.add("customer_name", "Customer name entered", "Risk Input!B5", bool(risk.customer_name), "Customer name is blank.")
    c.add(
        "policy_reference",
        "Policy reference entered",
        "Risk Input!B6",
        bool(risk.policy_reference),
        "Policy reference is blank.",
    )
    c.lookup("trade_code", "Trade code", "Risk Input!B8", risk.trade_code, reference.trade_rates)
    c.lookup("territory", "Territory", "Risk Input!B9", risk.territory, reference.territory_factors)
    c.add(
        "transaction_type",
        "Business type is New Business or Renewal",
        "Risk Input!B10",
        _in_list(risk.transaction_type, TRANSACTION_TYPES),
        f"Business type (B10) must be one of: {', '.join(TRANSACTION_TYPES)}.",
    )

    start, end = risk.policy_start_date, risk.policy_end_date
    if start is None or end is None:
        period_ok, period_message = False, "Policy start and end dates are both required."
    else:
        period_ok = end > start
        period_message = f"Policy end date {uk_date(end)} must be after the start date {uk_date(start)}."
    c.add("policy_period", "Policy end date is after the start date", "Risk Input!B11:B12", period_ok, period_message)

    c.add(
        "annual_turnover",
        "Annual turnover is greater than zero",
        "Risk Input!B15",
        (risk.annual_turnover or 0) > 0,
        "Annual turnover must be greater than zero.",
    )
    exposure_ok = (
        risk.number_of_employees is not None
        and risk.number_of_employees >= 0
        and risk.annual_payroll is not None
        and risk.annual_payroll >= 0
        and (risk.number_of_locations or 0) >= 1
    )
    c.add(
        "exposure",
        "Employees and payroll entered; at least one location",
        "Risk Input!B16:B18",
        exposure_ok,
        "Employees and payroll must be zero or more and there must be at least one location.",
    )
    c.add(
        "product",
        "Product is supported",
        "Risk Input!B21",
        _in_list(risk.product, SUPPORTED_PRODUCTS),
        f"Product must be: {', '.join(SUPPORTED_PRODUCTS)}.",
    )
    c.lookup("limit_of_indemnity", "Limit of indemnity", "Risk Input!B22", risk.limit_of_indemnity, reference.limit_factors)
    c.lookup("deductible", "Deductible", "Risk Input!B23", risk.deductible, reference.deductible_factors)
    c.lookup(
        "coverage_territory", "Coverage territory", "Risk Input!B24", risk.coverage_territory, reference.territory_factors
    )
    c.lookup("risk_quality", "Risk quality", "Risk Input!B27", risk.risk_quality, reference.risk_factors)

    credibility = risk.experience_credibility
    c.add(
        "experience_credibility",
        "Experience credibility is between 0% and 100%",
        "Risk Input!B28",
        credibility is not None and 0 <= credibility <= 1,
        "Experience credibility must be between 0% and 100%.",
    )
    expense, profit = risk.expense_ratio, risk.target_profit_ratio
    loadings_ok = (
        expense is not None
        and profit is not None
        and expense >= 0
        and profit >= 0
        and loadings_below_100_percent(expense, profit)
    )
    c.add(
        "loadings",
        "Expense and profit ratios are not negative and total below 100%",
        "Risk Input!B30:B31",
        loadings_ok,
        "Expense and target profit ratios must be zero or more and total less than 100%.",
    )
    adjustment = risk.underwriter_adjustment or 0.0
    band = f"{pct(UNDERWRITER_ADJUSTMENT_MIN, 0)} to {pct(UNDERWRITER_ADJUSTMENT_MAX, 0)}"
    c.add(
        "underwriter_adjustment",
        f"Underwriter adjustment within {band}",
        "Risk Input!B32",
        UNDERWRITER_ADJUSTMENT_MIN <= adjustment <= UNDERWRITER_ADJUSTMENT_MAX,
        f"Underwriter adjustment {pct(adjustment)} is outside the authority band of {band}.",
    )

    rating_year = risk.rating_year
    policy_years = [claim.policy_year for claim in inputs.claims_history if claim.policy_year is not None]
    if rating_year is None:
        year_ok, year_message = False, "Rating year is required."
    else:
        year_ok = all(policy_year < rating_year for policy_year in policy_years)
        year_message = f"Rating year {rating_year} must be after every claims policy year."
    c.add("rating_year", "Rating year is after every claims policy year", "Risk Input!B33", year_ok, year_message)

    if start is None or rating_year is None:
        aligned, aligned_message = False, "Policy start date and rating year are both required."
    else:
        aligned = start.year == rating_year
        aligned_message = f"Policy starts in {start.year} but the rating year is {rating_year}."
    c.add("rating_year_alignment", "Policy starts in the rating year", "Risk Input!B11, B33", aligned, aligned_message)


def large_claims_exceed_incurred(large_claims: float, incurred_claims: float) -> bool:
    """Large claims must be a subset of incurred claims; compared to the penny to ignore float noise."""
    return large_claims - incurred_claims > MONEY_TOLERANCE


def _validate_claims(
    c: _Checklist, claims: Sequence[ClaimYear], adjustment: ClaimsAdjustmentResult, rating_year: int | None
) -> None:
    policy_years = [claim.policy_year for claim in claims if claim.policy_year is not None]
    years_ok = bool(claims) and len(policy_years) == len(claims) and len(set(policy_years)) == len(policy_years)
    c.add(
        "claims_years",
        "Every claims row has a unique policy year",
        "Claims History!A5:A9",
        years_ok,
        "Claims history needs at least one row, every row needs a policy year and years must not repeat.",
    )
    stale = [
        claim
        for claim in claims
        if rating_year is not None
        and claim.policy_year is not None
        and rating_year - claim.policy_year > CLAIMS_LOOKBACK_YEARS
    ]
    c.add(
        "claims_window",
        f"Claims years are within {CLAIMS_LOOKBACK_YEARS} years of the rating year",
        "Claims History!A5:A9",
        not stale,
        f"Policy year(s) {_years(stale)} are more than {CLAIMS_LOOKBACK_YEARS} years before rating year {rating_year}.",
    )
    negative = [
        claim
        for claim in claims
        if min(claim.claim_count, claim.paid_claims, claim.outstanding_claims, claim.large_claims) < 0
    ]
    c.add(
        "claims_amounts",
        "Claim counts and amounts are not negative",
        "Claims History!B5:F9",
        not negative,
        f"Negative claim values in policy year(s): {_years(negative)}.",
    )
    oversized = [
        claim
        for claim in claims
        if large_claims_exceed_incurred(claim.large_claims, claim.paid_claims + claim.outstanding_claims)
    ]
    c.add(
        "large_claims",
        "Large claims do not exceed incurred claims",
        "Claims History!F5:F9",
        not oversized,
        f"Large claims exceed incurred claims in policy year(s): {_years(oversized)}.",
    )
    no_turnover = [claim for claim in claims if claim.annual_turnover <= 0]
    c.add(
        "historical_turnover",
        "Historical turnover is greater than zero",
        "Claims History!G5:G9",
        not no_turnover,
        f"Historical turnover must be greater than zero in policy year(s): {_years(no_turnover)}.",
    )
    unresolved = [row for row in adjustment.rows if row.adjusted_ultimate is None]
    unresolved_years = ", ".join(str(row.policy_year) for row in unresolved)
    c.add(
        "claims_lookups",
        "Every policy year is inflated and developed to ultimate",
        "Claims Adjustment!F5:M9",
        not unresolved,
        f"Inflation or development could not be applied to policy year(s): {unresolved_years}.",
    )


def validate_inputs(
    inputs: WorkbookInputs, reference: ReferenceData, adjustment: ClaimsAdjustmentResult
) -> ValidationReport:
    checklist = _Checklist()
    _validate_risk_input(checklist, inputs, reference)
    _validate_claims(checklist, inputs.claims_history, adjustment, inputs.risk_input.rating_year)
    return ValidationReport.from_checks(checklist.checks)
