"""The workbook's cell map: worksheet names and the cells other worksheets reference.

Rows follow the specification (e.g. Pricing Engine!B20 is the final quoted premium) and the
Risk Input layout is shared with the web rater's form, so both raters use the same cells.
"""

from __future__ import annotations

from rateriq.excel.expressions import ref
from rateriq.web.forms import RISK_INPUT_SECTIONS
from rateriq.web.sheets import SHEETS_BY_SLUG


def sheet_name(slug: str) -> str:
    return SHEETS_BY_SLUG[slug].title


INSTRUCTIONS = sheet_name("instructions")
DASHBOARD = sheet_name("dashboard")
RISK_INPUT = sheet_name("risk-input")
CLAIMS_HISTORY = sheet_name("claims-history")
CLAIMS_ADJUSTMENT = sheet_name("claims-adjustment")
EXPERIENCE = sheet_name("experience-rating")
BOOK = sheet_name("book-rating")
PRICING = sheet_name("pricing-engine")
SCENARIOS = sheet_name("scenario-analysis")
QUOTE = sheet_name("quote-summary")

RISK_ROWS: dict[str, int] = {spec.name: spec.row for section in RISK_INPUT_SECTIONS for spec in section.fields}


def risk(field: str, absolute: bool = False) -> str:
    """A Risk Input cell, e.g. ``'Risk Input'!B15`` (the specification's own style of reference)."""
    row = RISK_ROWS[field]
    return ref(RISK_INPUT, f"$B${row}" if absolute else f"B{row}")


EXPERIENCE_ROWS = {
    "historical_incurred": 5,
    "inflated_claims": 6,
    "adjusted_ultimate_claims": 7,
    "historical_turnover": 8,
    "experience_loss_rate": 9,
    "current_turnover": 10,
    "expected_claims": 11,
}
BOOK_ROWS = {
    "trade_base_rate": 5,
    "territory_factor": 6,
    "limit_factor": 7,
    "deductible_factor": 8,
    "risk_management_factor": 9,
    "adjusted_book_rate": 11,
    "annual_turnover": 12,
    "expected_claims": 14,
}
PRICING_ROWS = {
    "book_expected_claims": 5,
    "experience_expected_claims": 6,
    "book_credibility": 8,
    "experience_credibility": 9,
    "blended_expected_claims": 11,
    "expense_ratio": 13,
    "profit_ratio": 14,
    "technical_premium": 16,
    "underwriter_adjustment": 18,
    "final_quoted_premium": 20,
    "expected_loss_ratio": 22,
    "premium_rate": 23,
    "quote_status": 25,
}


def experience(field: str) -> str:
    return ref(EXPERIENCE, f"$B${EXPERIENCE_ROWS[field]}")


def book(field: str) -> str:
    return ref(BOOK, f"$B${BOOK_ROWS[field]}")


def pricing(field: str) -> str:
    return ref(PRICING, f"$B${PRICING_ROWS[field]}")


# Claims History / Claims Adjustment: one row per policy year from row 5, then a totals row.
CLAIMS_FIRST_ROW = 5


def claims_last_row(count: int) -> int:
    return CLAIMS_FIRST_ROW + count - 1


def claims_total_row(count: int) -> int:
    return CLAIMS_FIRST_ROW + count


def claims_range(sheet: str, column: str, count: int) -> str:
    return ref(sheet, f"${column}${CLAIMS_FIRST_ROW}:${column}${claims_last_row(count)}")


# Risk Input right-hand panel: live pricing, validation checks and validation parameters.
LIVE_PRICING_ROW = 3
CHECKS_HEADER_ROW = 12
CHECKS_FIRST_ROW = 13
CHECK_STATUS_COLUMN = "G"

# Defined names.
VALIDATION_CHECKS = "ValidationChecks"
UW_ADJ_MIN = "UWAdjMin"
UW_ADJ_MAX = "UWAdjMax"
CLAIMS_LOOKBACK = "ClaimsLookbackYears"
MONEY_TOLERANCE = "MoneyTolerance"
TRANSACTION_TYPES_LIST = "lstTransactionTypes"
PRODUCTS_LIST = "lstProducts"
TABLE_LISTS = {
    "trade_rates": "lstTradeCodes",
    "territory_factors": "lstTerritories",
    "limit_factors": "lstLimits",
    "deductible_factors": "lstDeductibles",
    "risk_factors": "lstRiskQualities",
}

# Scenario Analysis: results table, then the drivers and recalculation table.
SCENARIO_RESULTS_HEADER_ROW = 5
SCENARIO_RESULTS_FIRST_ROW = 6
SCENARIO_DRIVERS_HEADER_ROW = 17
SCENARIO_DRIVERS_FIRST_ROW = 18
