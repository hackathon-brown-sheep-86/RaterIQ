"""Worksheet registry - the 17 worksheets in workbook order (Section 2)."""

from __future__ import annotations

from dataclasses import dataclass

KIND_LABELS = {
    "guide": "Guide",
    "output": "Output",
    "input": "Editable input",
    "reference": "Reference table",
    "assumption": "Assumptions",
    "calculation": "Calculation",
}


@dataclass(frozen=True, slots=True)
class Sheet:
    number: int
    slug: str
    title: str
    kind: str
    template: str
    summary: str
    table: str | None = None
    key_format: str = "text"
    value_format: str = "factor"
    usage: str = ""

    @property
    def url(self) -> str:
        return f"/sheets/{self.slug}"


_REFERENCE = "sheets/reference_table.html"
_CALCULATION = "sheets/calculation.html"

SHEETS: tuple[Sheet, ...] = (
    Sheet(1, "instructions", "Instructions", "guide", "sheets/instructions.html",
          "How to use the rater, colour conventions, rating method and worksheet map."),
    Sheet(2, "dashboard", "Dashboard", "output", "sheets/dashboard.html",
          "Underwriting KPIs and four dynamic charts for the current quote."),
    Sheet(3, "risk-input", "Risk Input", "input", "sheets/risk_input.html",
          "Customer, policy, exposure, coverage and rating parameters. Blue cells are editable and "
          "recalculate the whole workbook."),
    Sheet(4, "trade-base-rates", "Trade Base Rates", "reference", _REFERENCE,
          "Base rate per GBP 1,000 turnover by trade.", table="trade_rates", value_format="decimal2",
          usage="Book Rating!B5 looks up Risk Input!B8 (Trade Code) with an exact match."),
    Sheet(5, "territory-factors", "Territory Factors", "reference", _REFERENCE,
          "Territorial relativities against the UK reference territory.", table="territory_factors",
          usage="Book Rating!B6 looks up Risk Input!B24 (Coverage Territory) with an exact match."),
    Sheet(6, "limit-factors", "Limit Factors", "reference", _REFERENCE,
          "Limit of indemnity relativities against the GBP 5m base limit.", table="limit_factors",
          key_format="gbp", usage="Book Rating!B7 looks up Risk Input!B22 (Limit of Indemnity) with an exact match."),
    Sheet(7, "deductible-factors", "Deductible Factors", "reference", _REFERENCE,
          "Deductible relativities against the GBP 5,000 base deductible.", table="deductible_factors",
          key_format="gbp", usage="Book Rating!B8 looks up Risk Input!B23 (Deductible) with an exact match."),
    Sheet(8, "risk-factors", "Risk Factors", "reference", _REFERENCE,
          "Risk management quality relativities.", table="risk_factors",
          usage="Book Rating!B9 looks up Risk Input!B27 (Risk Quality) with an exact match."),
    Sheet(9, "claims-history", "Claims History", "input", "sheets/claims_history.html",
          "Five years of synthetic claims experience (policy years 2022-2026). Blue cells are editable."),
    Sheet(10, "inflation-tables", "Inflation Tables", "assumption", _REFERENCE,
          "Annual claims inflation assumptions.", table="inflation_rates", value_format="pct",
          usage="Claims Adjustment columns F and G. The initial model applies Attritional and Large Claims "
          "inflation only; Bodily Injury and Property Damage are held for future extensions."),
    Sheet(11, "development-factors", "Development Factors", "assumption", _REFERENCE,
          "Claims development factors to ultimate by development age.", table="development_factors",
          key_format="months",
          usage="Claims Adjustment column L looks up the development age in months (column K) with an exact match."),
    Sheet(12, "claims-adjustment", "Claims Adjustment", "calculation", "sheets/claims_adjustment.html",
          "Historical claims split into attritional and large, inflated to the rating year and developed to ultimate."),
    Sheet(13, "experience-rating", "Experience Rating", "calculation", _CALCULATION,
          "Adjusted experience loss rate applied to current turnover."),
    Sheet(14, "book-rating", "Book Rating", "calculation", _CALCULATION,
          "Rating-table expected claims: trade base rate x territory x limit x deductible x risk factors."),
    Sheet(15, "pricing-engine", "Pricing Engine", "calculation", _CALCULATION,
          "Credibility-weighted expected claims, expense and profit loadings, and the final quoted premium."),
    Sheet(16, "scenario-analysis", "Scenario Analysis", "output", "sheets/scenario_analysis.html",
          "Eight independent what-if scenarios, each re-rating the book or experience components."),
    Sheet(17, "quote-summary", "Quote Summary", "output", "sheets/quote_summary.html",
          "Underwriting quotation. Every pricing value links directly to the Pricing Engine."),
)

SHEETS_BY_SLUG: dict[str, Sheet] = {sheet.slug: sheet for sheet in SHEETS}


def sheet_url(requested: object, default: str) -> str:
    """``requested`` if it is a worksheet URL, else ``default`` - keeps redirects inside the app."""
    return next((sheet.url for sheet in SHEETS if sheet.url == requested), default)
