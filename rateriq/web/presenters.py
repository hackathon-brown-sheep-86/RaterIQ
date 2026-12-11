"""View models: turn a calculated workbook into rows, highlights and chart data for each sheet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from rateriq.bulk.rating import Portfolio
from rateriq.config import ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY
from rateriq.engine.validation import large_claims_exceed_incurred
from rateriq.formatting import format_value, number, pct
from rateriq.models import RatingResult, RatingTable, ReferenceData, TableRow, normalise_key
from rateriq.web.forms import (
    CLAIM_INPUT_COLUMNS,
    RISK_INPUT_SECTIONS,
    claims_input_values,
    risk_input_options,
    risk_input_values,
)
from rateriq.web.session import SessionState
from rateriq.web.sheets import Sheet


@dataclass(frozen=True, slots=True)
class CellRow:
    """One worksheet row on a key/value calculation sheet."""

    row: int
    label: str
    cell: str = ""
    value: object = None
    fmt: str = "text"
    formula: str = ""
    driver: str = ""
    style: str = "calc"  # calc | result | section | status


def _section(row: int, title: str) -> CellRow:
    return CellRow(row=row, label=title, style="section")


def _shown(value: object, fmt: str) -> str:
    return "(blank)" if value is None or value == "" else format_value(value, fmt)


# --------------------------------------------------------------------------- calculation sheets


def experience_rows(wb: RatingResult) -> list[CellRow]:
    e = wb.experience
    return [
        _section(4, "Adjusted Claims Experience"),
        CellRow(5, "Historical Incurred Claims", "B5", e.historical_incurred, "gbp", "='Claims Adjustment'!B10"),
        CellRow(6, "Inflated Claims", "B6", e.inflated_claims, "gbp", "='Claims Adjustment'!J10"),
        CellRow(7, "Adjusted Ultimate Claims", "B7", e.adjusted_ultimate_claims, "gbp", "='Claims Adjustment'!M10"),
        CellRow(8, "Historical Turnover", "B8", e.historical_turnover, "gbp", "='Claims Adjustment'!N10"),
        CellRow(9, "Experience Loss Rate (per £1,000 turnover)", "B9", e.experience_loss_rate, "rate",
                "=IFERROR(B7/B8*1000,0)"),
        CellRow(10, "Current Turnover", "B10", e.current_turnover, "gbp", "='Risk Input'!B15"),
        CellRow(11, "Experience Expected Claims", "B11", e.expected_claims, "gbp2", "=B9*B10/1000", style="result"),
    ]


def lookup_formula(table: RatingTable, key: str, numeric: bool = False) -> str:
    """The Excel rater's exact-match lookup (rateriq/excel/expressions.py).

    Blank keys give #N/A, and text keys have Excel's wildcards (* ? ~) escaped so MATCH is literal.
    """
    escaped = f'SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM({key}),"~","~~"),"*","~*"),"?","~?")'
    match_key = key if numeric else escaped
    lookup = f"INDEX({table.name}[{table.value_label}],MATCH({match_key},{table.name}[{table.key_label}],0))"
    return f"=IF(ISBLANK({key}),NA(),{lookup})" if numeric else f"={lookup}"


def book_rows(wb: RatingResult, reference: ReferenceData) -> list[CellRow]:
    risk, b = wb.inputs.risk_input, wb.book
    trade = reference.trade_rates.find(risk.trade_code)
    trade_driver = f"Trade code {_shown(risk.trade_code, 'text')}" + (f" – {trade.description}" if trade else "")
    return [
        _section(4, "Rating Factors"),
        CellRow(5, "Trade Base Rate (per £1,000 turnover)", "B5", b.trade_base_rate, "decimal2",
                lookup_formula(reference.trade_rates, "'Risk Input'!B8"), trade_driver),
        CellRow(6, "Territory Factor", "B6", b.territory_factor, "factor",
                lookup_formula(reference.territory_factors, "'Risk Input'!B24"),
                f"Coverage territory {_shown(risk.coverage_territory, 'text')}"),
        CellRow(7, "Limit Factor", "B7", b.limit_factor, "factor",
                lookup_formula(reference.limit_factors, "'Risk Input'!B22", numeric=True),
                f"Limit of indemnity {_shown(risk.limit_of_indemnity, 'gbp')}"),
        CellRow(8, "Deductible Factor", "B8", b.deductible_factor, "factor",
                lookup_formula(reference.deductible_factors, "'Risk Input'!B23", numeric=True),
                f"Deductible {_shown(risk.deductible, 'gbp')}"),
        CellRow(9, "Risk Management Factor", "B9", b.risk_management_factor, "factor",
                lookup_formula(reference.risk_factors, "'Risk Input'!B27"),
                f"Risk quality {_shown(risk.risk_quality, 'text')}"),
        _section(10, "Book Rate"),
        CellRow(11, "Adjusted Book Rate (per £1,000 turnover)", "B11", b.adjusted_book_rate, "rate", "=PRODUCT(B5:B9)"),
        CellRow(12, "Annual Turnover", "B12", b.annual_turnover, "gbp", "='Risk Input'!B15"),
        _section(13, "Result"),
        CellRow(14, "Book Expected Claims", "B14", b.expected_claims, "gbp2", "=B11*B12/1000", style="result"),
    ]


def pricing_rows(wb: RatingResult) -> list[CellRow]:
    p = wb.pricing
    status_driver = (
        "All validation checks passed"
        if p.quote_valid
        else f"{wb.validation.error_count} validation check(s) failed"
    )
    return [
        _section(4, "Expected Claims"),
        CellRow(5, "Book Expected Claims", "B5", p.book_expected_claims, "gbp2", "='Book Rating'!B14"),
        CellRow(6, "Experience Expected Claims", "B6", p.experience_expected_claims, "gbp2", "='Experience Rating'!B11"),
        _section(7, "Credibility Weighting"),
        CellRow(8, "Book Credibility", "B8", p.book_credibility, "pct", "='Risk Input'!B29"),
        CellRow(9, "Experience Credibility", "B9", p.experience_credibility, "pct", "='Risk Input'!B28"),
        _section(10, "Blended Claims"),
        CellRow(11, "Blended Expected Claims", "B11", p.blended_expected_claims, "gbp2", "=B5*B8+B6*B9", style="result"),
        _section(12, "Loadings"),
        CellRow(13, "Expense Ratio", "B13", p.expense_ratio, "pct", "='Risk Input'!B30"),
        CellRow(14, "Profit Ratio", "B14", p.profit_ratio, "pct", "='Risk Input'!B31"),
        _section(15, "Technical Premium"),
        CellRow(16, "Technical Premium", "B16", p.technical_premium, "gbp2",
                "=IF(ROUND(B13+B14,9)<1,IFERROR(B11/(1-B13-B14),0),0)", style="result"),
        _section(17, "Underwriter Adjustment"),
        CellRow(18, "Underwriter Adjustment", "B18", p.underwriter_adjustment, "signed_pct", "='Risk Input'!B32"),
        _section(19, "Final Premium"),
        CellRow(20, "Final Quoted Premium", "B20", p.final_quoted_premium, "gbp2", "=B16*(1+B18)", style="result"),
        _section(21, "Key Ratios"),
        CellRow(22, "Expected Loss Ratio", "B22", p.expected_loss_ratio, "pct", "=IFERROR(B11/B20,0)"),
        CellRow(23, "Premium Rate (per £1,000 turnover)", "B23", p.premium_rate, "rate",
                "=IFERROR(B20/'Risk Input'!B15*1000,0)"),
        _section(24, "Quote Status"),
        CellRow(25, "Quote Status", "B25", p.quote_status, "text",
                '=IF(COUNTIF(ValidationChecks,"FAIL")=0,"VALID","INVALID")', status_driver, style="status"),
    ]


# --------------------------------------------------------------------------- claims adjustment


@dataclass(frozen=True, slots=True)
class Column:
    letter: str
    header: str
    field: str
    fmt: str
    formula: str
    total: bool = False


ADJUSTMENT_COLUMNS: tuple[Column, ...] = (
    Column("A", "Policy Year", "policy_year", "year", "=IF(ISBLANK('Claims History'!A5),NA(),'Claims History'!A5)"),
    Column("B", "Original Incurred Claims", "original_incurred", "gbp", "='Claims History'!E5", True),
    Column("C", "Large Claims", "large_claims", "gbp", "='Claims History'!F5", True),
    Column("D", "Attritional Claims", "attritional_claims", "gbp", "=B5-C5", True),
    Column("E", "Years to Rating", "years_to_rating", "integer",
           "=IF(ISBLANK('Risk Input'!$B$33),NA(),'Risk Input'!$B$33-A5)"),
    Column("F", "Attritional Inflation", "attritional_inflation", "pct",
           '=INDEX(tblInflationRates[Annual Inflation],MATCH("Attritional",tblInflationRates[Claim Type],0))'),
    Column("G", "Large Claims Inflation", "large_claims_inflation", "pct",
           '=INDEX(tblInflationRates[Annual Inflation],MATCH("Large Claims",tblInflationRates[Claim Type],0))'),
    Column("H", "Inflated Attritional Claims", "inflated_attritional", "gbp", "=D5*(1+F5)^E5", True),
    Column("I", "Inflated Large Claims", "inflated_large", "gbp", "=C5*(1+G5)^E5", True),
    Column("J", "Total Inflated Claims", "total_inflated", "gbp", "=H5+I5", True),
    Column("K", "Development Age (Months)", "development_age", "integer",
           "=MIN(E5*12,MAX(tblDevelopmentFactors[Development Age (Months)]))"),
    Column("L", "Development Factor", "development_factor", "factor",
           "=INDEX(tblDevelopmentFactors[Development Factor],"
           "MATCH(K5,tblDevelopmentFactors[Development Age (Months)],0))"),
    Column("M", "Adjusted Ultimate Claims", "adjusted_ultimate", "gbp", "=J5*L5", True),
    Column("N", "Historical Turnover", "historical_turnover", "gbp", "='Claims History'!G5", True),
    Column("O", "Adjusted Loss Rate (per £1,000)", "adjusted_loss_rate", "rate", "=M5/N5*1000", True),
)


def loss_rate_bars(wb: RatingResult) -> list[int]:
    """Data-bar widths (conditional formatting) for column O."""
    rates = [row.adjusted_loss_rate or 0.0 for row in wb.claims_adjustment.rows]
    peak = max(rates, default=0.0)
    return [round(max(rate, 0.0) / peak * 100) if peak > 0 else 0 for rate in rates]


# --------------------------------------------------------------------------- reference tables


def active_reference_keys(wb: RatingResult, table_name: str) -> set[object]:
    risk = wb.inputs.risk_input
    keys: dict[str, list[object]] = {
        "trade_rates": [risk.trade_code],
        "territory_factors": [risk.coverage_territory],
        "limit_factors": [risk.limit_of_indemnity],
        "deductible_factors": [risk.deductible],
        "risk_factors": [risk.risk_quality],
        "inflation_rates": [ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY],
        "development_factors": [row.development_age for row in wb.claims_adjustment.rows],
    }
    return {normalised for key in keys.get(table_name, []) if (normalised := normalise_key(key)) is not None}


def reference_rows(wb: RatingResult, table_name: str, table: RatingTable) -> list[tuple[TableRow, bool]]:
    active = active_reference_keys(wb, table_name)
    return [(row, normalise_key(row.key) in active) for row in table.rows]


# --------------------------------------------------------------------------- risk input


def risk_input_notes(wb: RatingResult, reference: ReferenceData) -> dict[str, str]:
    risk, book = wb.inputs.risk_input, wb.book
    notes = {spec.name: spec.note for section in RISK_INPUT_SECTIONS for spec in section.fields}

    def factor_note(value: float | None, label: str) -> str:
        return f"{label} {number(value)}" if value is not None else f"{label} #N/A – not in table"

    trade = reference.trade_rates.find(risk.trade_code)
    notes["trade_code"] = (
        f"{trade.description} · base rate {number(trade.value)} per £1,000" if trade else "#N/A – not in tblTradeRates"
    )
    notes["limit_of_indemnity"] = factor_note(book.limit_factor, "Limit factor")
    notes["deductible"] = factor_note(book.deductible_factor, "Deductible factor")
    notes["coverage_territory"] = factor_note(book.territory_factor, "Territory factor (drives Book Rating)")
    notes["risk_quality"] = factor_note(book.risk_management_factor, "Risk management factor")
    return notes


# --------------------------------------------------------------------------- dashboard

_SCENARIO_CHART_LABELS = {
    "base": "Base Case",
    "improved_risk_management": "Improved Risk Mgmt",
    "poor_risk_management": "Poor Risk Mgmt",
    "deductible_25k": "Deductible £25k",
    "deductible_1k": "Deductible £1k",
    "limit_10m": "Limit £10m",
    "adverse_claims": "Adverse Claims +30%",
    "higher_inflation": "Inflation +2 pts",
}


def _r(value: float | None) -> float:
    return round(value or 0.0, 2)


def _components(technical: float, expenses: float, profit: float, final: float) -> list[dict[str, object]]:
    """Waterfall from expected claims through loadings and the underwriter adjustment to the final premium."""
    claims_component = technical - expenses - profit
    return [
        {"label": "Expected Claims", "start": 0, "end": _r(claims_component), "kind": "claims"},
        {"label": "Expenses", "start": _r(claims_component), "end": _r(claims_component + expenses), "kind": "load"},
        {"label": "Profit", "start": _r(claims_component + expenses), "end": _r(technical), "kind": "load"},
        {"label": "Technical Premium", "start": 0, "end": _r(technical), "kind": "total"},
        {"label": "UW Adjustment", "start": _r(technical), "end": _r(final), "kind": "adjust"},
        {"label": "Final Premium", "start": 0, "end": _r(final), "kind": "final"},
    ]


def dashboard_charts(wb: RatingResult) -> dict[str, object]:
    p = wb.pricing
    expenses = p.technical_premium * p.expense_ratio
    profit = p.technical_premium * p.profit_ratio
    rows = wb.claims_adjustment.rows
    return {
        "bookVsExperience": {
            "labels": [
                f"Book rating ({pct(p.book_credibility, 0)})",
                f"Experience rating ({pct(p.experience_credibility, 0)})",
                "Blended",
            ],
            "values": [_r(p.book_expected_claims), _r(p.experience_expected_claims), _r(p.blended_expected_claims)],
        },
        "claimsTrend": {
            "labels": [format_value(row.policy_year, "year") for row in rows],
            "incurred": [_r(row.original_incurred) for row in rows],
            "ultimate": [_r(row.adjusted_ultimate) for row in rows],
            "lossRate": [round(row.adjusted_loss_rate or 0.0, 4) for row in rows],
            "bookRate": round(wb.book.adjusted_book_rate or 0.0, 4),
        },
        "scenarios": {
            "keys": [s.key for s in wb.scenarios],
            "labels": [_SCENARIO_CHART_LABELS.get(s.key, s.name) for s in wb.scenarios],
            "values": [_r(s.quoted_premium) for s in wb.scenarios],
            "differences": [_r(s.premium_difference) for s in wb.scenarios],
        },
        "components": _components(p.technical_premium, expenses, profit, p.final_quoted_premium),
    }


def portfolio_charts(portfolio: Portfolio) -> dict[str, object]:
    """The policy Dashboard's four charts, totalled across the valid quotes of a bulk batch."""
    book_rate = portfolio.book_expected_claims / portfolio.turnover * 1000 if portfolio.turnover else 0.0
    return {
        "bookVsExperience": {
            "labels": ["Book rating", "Experience rating", "Blended"],
            "values": [
                _r(portfolio.book_expected_claims),
                _r(portfolio.experience_expected_claims),
                _r(portfolio.blended_expected_claims),
            ],
        },
        "claimsTrend": {
            "labels": [str(year.policy_year) for year in portfolio.trend],
            "incurred": [_r(year.incurred) for year in portfolio.trend],
            "ultimate": [_r(year.ultimate) for year in portfolio.trend],
            "lossRate": [round(year.loss_rate, 4) for year in portfolio.trend],
            "bookRate": round(book_rate, 4),
        },
        "scenarios": {
            "keys": [s.key for s in portfolio.scenarios],
            "labels": [_SCENARIO_CHART_LABELS.get(s.key, s.name) for s in portfolio.scenarios],
            "values": [_r(s.quoted_premium) for s in portfolio.scenarios],
            "differences": [_r(s.difference) for s in portfolio.scenarios],
        },
        "components": _components(
            portfolio.technical_premium, portfolio.expenses, portfolio.profit, portfolio.final_quoted_premium
        ),
    }


def batch_context(state: SessionState) -> dict[str, object]:
    """Template variables describing the uploaded batch and the batch policy being viewed."""
    return {
        "batch": state.batch,
        "viewing_batch": state.viewing_batch,
        "batch_index": state.active,
        "batch_policy": state.active_policy,
        "target": state.target,  # posted back by editable forms so changes apply to what the page showed
    }


# --------------------------------------------------------------------------- dispatch

ContextBuilder = Callable[[Sheet, RatingResult, ReferenceData], dict[str, object]]


def _risk_input(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    risk = wb.inputs.risk_input
    return {
        "sections": RISK_INPUT_SECTIONS,
        "values": risk_input_values(risk),
        "options": risk_input_options(risk, reference),
        "notes": risk_input_notes(wb, reference),
    }


def _claims_history(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    return {
        "claim_values": claims_input_values(wb.inputs.claims_history),
        "claim_columns": CLAIM_INPUT_COLUMNS,
        "oversized": [large_claims_exceed_incurred(row.large_claims, row.incurred_claims) for row in wb.claims_history.rows],
    }


def _reference_table(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    table = reference.table(sheet.table or "")
    return {"table": table, "table_rows": reference_rows(wb, sheet.table or "", table)}


def _quote(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    return {"trade": reference.trade_rates.find(wb.inputs.risk_input.trade_code), "today": date.today()}


def _dashboard(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    return {**_quote(sheet, wb, reference), "charts": dashboard_charts(wb)}


_BUILDERS: dict[str, ContextBuilder] = {
    "risk-input": _risk_input,
    "claims-history": _claims_history,
    "claims-adjustment": lambda sheet, wb, ref: {"columns": ADJUSTMENT_COLUMNS, "bars": loss_rate_bars(wb)},
    "experience-rating": lambda sheet, wb, ref: {"rows": experience_rows(wb)},
    "book-rating": lambda sheet, wb, ref: {"rows": book_rows(wb, ref)},
    "pricing-engine": lambda sheet, wb, ref: {"rows": pricing_rows(wb)},
    "dashboard": _dashboard,
    "quote-summary": _quote,
}


def sheet_context(sheet: Sheet, wb: RatingResult, reference: ReferenceData) -> dict[str, object]:
    if sheet.table:
        return _reference_table(sheet, wb, reference)
    builder = _BUILDERS.get(sheet.slug)
    return builder(sheet, wb, reference) if builder else {}


__all__ = ["ADJUSTMENT_COLUMNS", "CellRow", "dashboard_charts", "sheet_context"]
