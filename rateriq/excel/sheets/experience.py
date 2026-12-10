"""13. Experience Rating (Section 13)."""

from __future__ import annotations

from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.expressions import ref
from rateriq.excel.sheets._calc import CalcRow, render, section
from rateriq.web.sheets import Sheet


def build(ctx: BuildContext, sheet: Sheet) -> None:
    e = ctx.result.experience
    total = L.claims_total_row(ctx.claims_count)
    adjustment = lambda column: ref(L.CLAIMS_ADJUSTMENT, f"{column}{total}")  # noqa: E731
    rows = [
        section(4, "Adjusted Claims Experience"),
        CalcRow(5, "Historical Incurred Claims", adjustment("B"), e.historical_incurred, "gbp"),
        CalcRow(6, "Inflated Claims", adjustment("J"), e.inflated_claims, "gbp"),
        CalcRow(7, "Adjusted Ultimate Claims", adjustment("M"), e.adjusted_ultimate_claims, "gbp"),
        CalcRow(8, "Historical Turnover", adjustment("N"), e.historical_turnover, "gbp"),
        CalcRow(9, "Experience Loss Rate (per £1,000 turnover)", "IFERROR(B7/B8*1000,0)", e.experience_loss_rate, "rate"),
        CalcRow(10, "Current Turnover", L.risk("annual_turnover"), e.current_turnover, "gbp"),
        CalcRow(11, "Experience Expected Claims", "B9*B10/1000", e.expected_claims, "gbp2", style="result"),
    ]
    render(ctx.add_sheet(sheet), rows)
