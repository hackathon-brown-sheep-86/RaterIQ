"""Calculated outputs - the green cells of each calculation worksheet.

Field comments give the worksheet cell each value occupies. ``None`` represents an Excel
error value (e.g. ``#N/A`` from a failed exact-match lookup) that propagates until an
``IFERROR`` in the specification catches it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from rateriq.models.inputs import WorkbookInputs


@dataclass(frozen=True, slots=True)
class ClaimsHistoryRow:
    """Claims History rows 5-9 (row 10 holds totals)."""

    policy_year: int | None  # A
    claim_count: int  # B
    paid_claims: float  # C
    outstanding_claims: float  # D
    incurred_claims: float  # E = C + D
    large_claims: float  # F
    annual_turnover: float  # G
    claim_frequency: float  # H = B / G * 1,000,000
    average_claim_cost: float  # I = E / B


@dataclass(frozen=True, slots=True)
class ClaimsHistoryResult:
    rows: tuple[ClaimsHistoryRow, ...]
    totals: ClaimsHistoryRow


@dataclass(frozen=True, slots=True)
class ClaimsAdjustmentRow:
    """Claims Adjustment rows 5-9, columns A-O (Section 12)."""

    policy_year: int | None  # A
    original_incurred: float  # B
    large_claims: float  # C
    attritional_claims: float  # D = B - C
    years_to_rating: int | None  # E
    attritional_inflation: float | None  # F
    large_claims_inflation: float | None  # G
    inflated_attritional: float | None  # H = D * (1 + F) ^ E
    inflated_large: float | None  # I = C * (1 + G) ^ E
    total_inflated: float | None  # J = H + I
    development_age: int | None  # K
    development_factor: float | None  # L (exact-match lookup)
    adjusted_ultimate: float | None  # M = J * L
    historical_turnover: float  # N
    adjusted_loss_rate: float | None  # O = M / N * 1000


@dataclass(frozen=True, slots=True)
class ClaimsAdjustmentTotals:
    """Claims Adjustment row 10."""

    original_incurred: float  # B10
    large_claims: float  # C10
    attritional_claims: float  # D10
    inflated_attritional: float | None  # H10
    inflated_large: float | None  # I10
    total_inflated: float | None  # J10
    adjusted_ultimate: float | None  # M10
    historical_turnover: float  # N10
    adjusted_loss_rate: float | None  # O10 = M10 / N10 * 1000


@dataclass(frozen=True, slots=True)
class ClaimsAdjustmentResult:
    rows: tuple[ClaimsAdjustmentRow, ...]
    totals: ClaimsAdjustmentTotals


@dataclass(frozen=True, slots=True)
class ExperienceRatingResult:
    historical_incurred: float  # B5
    inflated_claims: float | None  # B6
    adjusted_ultimate_claims: float | None  # B7
    historical_turnover: float  # B8
    experience_loss_rate: float  # B9 = IFERROR(B7/B8*1000,0)
    current_turnover: float  # B10
    expected_claims: float  # B11 = B9*B10/1000


@dataclass(frozen=True, slots=True)
class BookRatingResult:
    trade_base_rate: float | None  # B5
    territory_factor: float | None  # B6
    limit_factor: float | None  # B7
    deductible_factor: float | None  # B8
    risk_management_factor: float | None  # B9
    adjusted_book_rate: float | None  # B11 = PRODUCT(B5:B9)
    annual_turnover: float  # B12
    expected_claims: float | None  # B14 = B11*B12/1000


@dataclass(frozen=True, slots=True)
class PricingResult:
    book_expected_claims: float | None  # B5
    experience_expected_claims: float  # B6
    book_credibility: float  # B8
    experience_credibility: float  # B9
    blended_expected_claims: float | None  # B11 = B5*B8+B6*B9
    expense_ratio: float  # B13
    profit_ratio: float  # B14
    technical_premium: float  # B16 = IF(ROUND(B13+B14,9)<1, IFERROR(B11/(1-B13-B14),0), 0)
    underwriter_adjustment: float  # B18
    final_quoted_premium: float  # B20 = B16*(1+B18)
    expected_loss_ratio: float  # B22 = IFERROR(B11/B20,0)
    premium_rate: float  # B23 = IFERROR(B20/'Risk Input'!B15*1000,0)
    quote_valid: bool  # B25 - VALID only when every validation check passes

    @property
    def quote_status(self) -> str:
        return "VALID" if self.quote_valid else "INVALID"


@dataclass(frozen=True, slots=True)
class ValidationCheck:
    code: str
    description: str
    location: str
    passed: bool
    message: str


@dataclass(frozen=True, slots=True)
class ValidationReport:
    checks: tuple[ValidationCheck, ...]
    is_valid: bool
    error_count: int

    @classmethod
    def from_checks(cls, checks: Iterable[ValidationCheck]) -> ValidationReport:
        checks = tuple(checks)
        failures = sum(1 for check in checks if not check.passed)
        return cls(checks=checks, is_valid=failures == 0, error_count=failures)

    @property
    def errors(self) -> tuple[ValidationCheck, ...]:
        return tuple(check for check in self.checks if not check.passed)


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    key: str
    name: str
    component: str
    change: str
    book_expected_claims: float | None
    experience_expected_claims: float
    blended_expected_claims: float | None
    technical_premium: float
    quoted_premium: float
    premium_difference: float
    percentage_difference: float
    is_valid: bool


@dataclass(frozen=True, slots=True)
class RatingResult:
    """The fully calculated workbook for one set of inputs."""

    inputs: WorkbookInputs
    claims_history: ClaimsHistoryResult
    claims_adjustment: ClaimsAdjustmentResult
    experience: ExperienceRatingResult
    book: BookRatingResult
    pricing: PricingResult
    validation: ValidationReport
    scenarios: tuple[ScenarioResult, ...] = ()
    commentary: tuple[str, ...] = ()
