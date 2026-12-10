"""Editable workbook inputs: the *Risk Input* and *Claims History* worksheets.

Percentages are stored as fractions exactly as Excel stores them (``0.40`` displays as 40%).
``None`` represents a blank cell. Field defaults reproduce the specification's demo case.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

_INPUT_CONFIG = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True, allow_inf_nan=False)

# Sanity bounds only: values outside them are unreadable typos and are rejected (HTTP 422) so they
# can never break the arithmetic. Realistic business ranges are enforced by the validation checks.
MAX_AMOUNT = 1e12
MAX_COUNT = 10_000_000
MAX_RATIO = 100.0
MIN_YEAR, MAX_YEAR = 1900, 2100

Amount = Annotated[float, Field(ge=-MAX_AMOUNT, le=MAX_AMOUNT)]
Count = Annotated[int, Field(ge=-MAX_COUNT, le=MAX_COUNT)]
Ratio = Annotated[float, Field(ge=-MAX_RATIO, le=MAX_RATIO)]
Year = Annotated[int, Field(ge=MIN_YEAR, le=MAX_YEAR)]


class RiskInput(BaseModel):
    """Risk Input worksheet - column A holds field names, column B the values (Section 3)."""

    model_config = _INPUT_CONFIG

    customer_name: str = Field("ABC Manufacturing Ltd", description="B5 Customer Name")
    policy_reference: str = Field("PL-2027-001", description="B6 Policy Reference")
    business_type: str = Field("Manufacturing", description="B7 Business Type (industry description)")
    trade_code: str = Field("T004", description="B8 Trade Code - looked up in tblTradeRates")
    territory: str = Field("UK", description="B9 Territory - the insured's home territory (informational)")
    transaction_type: str = Field("Renewal", description="B10 Business Type - 'New Business' or 'Renewal'")
    policy_start_date: date | None = Field(date(2027, 1, 1), description="B11 Policy Start Date")
    policy_end_date: date | None = Field(date(2027, 12, 31), description="B12 Policy End Date")
    annual_turnover: Amount | None = Field(12_000_000.0, description="B15 Annual Turnover (GBP)")
    number_of_employees: Count | None = Field(250, description="B16 Number of Employees")
    annual_payroll: Amount | None = Field(8_000_000.0, description="B17 Annual Payroll (GBP)")
    number_of_locations: Count | None = Field(3, description="B18 Number of Locations")
    product: str = Field("Public Liability", description="B21 Product")
    limit_of_indemnity: Amount | None = Field(5_000_000.0, description="B22 Limit of Indemnity - tblLimitFactors")
    deductible: Amount | None = Field(5_000.0, description="B23 Deductible - tblDeductibleFactors")
    coverage_territory: str = Field(
        "UK", description="B24 Coverage Territory - drives the territory factor (tblTerritoryFactors)"
    )
    risk_quality: str = Field("Average", description="B27 Risk Quality - tblRiskFactors")
    experience_credibility: Ratio | None = Field(0.40, description="B28 Experience Credibility (fraction)")
    expense_ratio: Ratio | None = Field(0.22, description="B30 Expense Ratio (fraction)")
    target_profit_ratio: Ratio | None = Field(0.10, description="B31 Target Profit Ratio (fraction)")
    underwriter_adjustment: Ratio | None = Field(0.0, description="B32 Underwriter Adjustment (fraction)")
    rating_year: Year | None = Field(2027, description="B33 Rating Year")

    @property
    def book_credibility(self) -> float:
        """B29 ``=1-B28``."""
        return 1 - (self.experience_credibility or 0.0)


class ClaimYear(BaseModel):
    """One policy year of the Claims History worksheet (input columns only)."""

    model_config = _INPUT_CONFIG

    policy_year: Year | None = Field(None, description="A Policy Year")
    claim_count: Count = Field(0, description="B Claim Count")
    paid_claims: Amount = Field(0.0, description="C Paid Claims (GBP)")
    outstanding_claims: Amount = Field(0.0, description="D Outstanding Claims (GBP)")
    large_claims: Amount = Field(0.0, description="F Large Claims (GBP) - a subset of incurred claims")
    annual_turnover: Amount = Field(0.0, description="G Annual Turnover for the policy year (GBP)")


def _default_claims_history() -> tuple[ClaimYear, ...]:
    from rateriq.data import load_default_claims_history

    return load_default_claims_history()


class WorkbookInputs(BaseModel):
    """Everything an underwriter can edit. Omitted sections fall back to the demo case."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    risk_input: RiskInput = Field(default_factory=RiskInput)
    claims_history: tuple[ClaimYear, ...] = Field(default_factory=_default_claims_history, max_length=20)
