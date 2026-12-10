"""14. Book Rating (Section 14): exact-match lookups into the rating tables."""

from __future__ import annotations

from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.sheets._calc import CalcRow, render, section
from rateriq.formatting import gbp
from rateriq.models import RatingTable
from rateriq.web.sheets import Sheet


def lookup(table: RatingTable, key: str, numeric: bool = False) -> str:
    builder = x.lookup_number if numeric else x.lookup_text
    return builder(key, table.name, table.key_label, table.value_label)


def _shown_text(cell: str) -> str:
    return f'IF(TRIM({cell})="","(blank)",TRIM({cell}))'


def _shown_gbp(cell: str) -> str:
    return f'IF(ISBLANK({cell}),"(blank)",IFERROR({x.gbp_text(cell)},{cell}&""))'


def build(ctx: BuildContext, sheet: Sheet) -> None:
    ref, risk, b = ctx.reference, ctx.inputs.risk_input, ctx.result.book
    trade = ref.trade_rates.find(risk.trade_code)
    code = L.risk("trade_code")
    industry = x.lookup_text(code, ref.trade_rates.name, ref.trade_rates.key_label, ref.trade_rates.description_label)

    def shown(value: object, money: bool = False) -> str:
        if value is None or value == "":
            return "(blank)"
        return gbp(value) if money else str(value)

    rows = [
        section(4, "Rating Factors"),
        CalcRow(
            5, "Trade Base Rate (per £1,000 turnover)", lookup(ref.trade_rates, code), b.trade_base_rate, "decimal2",
            driver=f'"Trade code "&{_shown_text(code)}&IFERROR(" – "&{industry},"")',
            driver_expected=f"Trade code {shown(risk.trade_code)}" + (f" – {trade.description}" if trade else ""),
        ),
        CalcRow(
            6, "Territory Factor", lookup(ref.territory_factors, L.risk("coverage_territory")), b.territory_factor,
            "factor",
            driver=f'"Coverage territory "&{_shown_text(L.risk("coverage_territory"))}',
            driver_expected=f"Coverage territory {shown(risk.coverage_territory)}",
        ),
        CalcRow(
            7, "Limit Factor", lookup(ref.limit_factors, L.risk("limit_of_indemnity"), numeric=True), b.limit_factor,
            "factor",
            driver=f'"Limit of indemnity "&{_shown_gbp(L.risk("limit_of_indemnity"))}',
            driver_expected=f"Limit of indemnity {shown(risk.limit_of_indemnity, money=True)}",
        ),
        CalcRow(
            8, "Deductible Factor", lookup(ref.deductible_factors, L.risk("deductible"), numeric=True),
            b.deductible_factor, "factor",
            driver=f'"Deductible "&{_shown_gbp(L.risk("deductible"))}',
            driver_expected=f"Deductible {shown(risk.deductible, money=True)}",
        ),
        CalcRow(
            9, "Risk Management Factor", lookup(ref.risk_factors, L.risk("risk_quality")), b.risk_management_factor,
            "factor",
            driver=f'"Risk quality "&{_shown_text(L.risk("risk_quality"))}',
            driver_expected=f"Risk quality {shown(risk.risk_quality)}",
        ),
        section(10, "Book Rate"),
        CalcRow(11, "Adjusted Book Rate (per £1,000 turnover)", "PRODUCT(B5:B9)", b.adjusted_book_rate, "rate"),
        CalcRow(12, "Annual Turnover", L.risk("annual_turnover"), b.annual_turnover, "gbp"),
        section(13, "Result"),
        CalcRow(14, "Book Expected Claims", "B11*B12/1000", b.expected_claims, "gbp2", style="result"),
    ]
    render(ctx.add_sheet(sheet), rows)
