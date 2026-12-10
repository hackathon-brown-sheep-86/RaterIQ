"""12. Claims Adjustment (Section 12): split, trend and develop each policy year to the rating year."""

from __future__ import annotations

from rateriq.config import ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY
from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.styles import CHART_BLUE, MUTED, NAVY
from rateriq.web.presenters import ADJUSTMENT_COLUMNS
from rateriq.web.sheets import Sheet


def column_formulas(ctx: BuildContext, r: int) -> dict[str, str]:
    """Formulas for policy-year row ``r``, keyed by column letter."""
    inflation, development = ctx.reference.inflation_rates, ctx.reference.development_factors
    rating_year = L.risk("rating_year", absolute=True)

    def history(column: str) -> str:
        return x.ref(L.CLAIMS_HISTORY, f"{column}{r}")

    def inflation_rate(key: str) -> str:
        rates = x.column(inflation.name, inflation.value_label)
        return f"INDEX({rates},MATCH({x.literal(key)},{x.column(inflation.name, inflation.key_label)},0))"

    ages = x.column(development.name, development.key_label)
    return {
        "A": f"IF(ISBLANK({history('A')}),NA(),{history('A')})",
        "B": history("E"),
        "C": history("F"),
        "D": f"B{r}-C{r}",
        "E": f"IF(ISBLANK({rating_year}),NA(),{rating_year}-A{r})",
        "F": inflation_rate(ATTRITIONAL_INFLATION_KEY),
        "G": inflation_rate(LARGE_CLAIMS_INFLATION_KEY),
        "H": f"D{r}*(1+F{r})^E{r}",
        "I": f"C{r}*(1+G{r})^E{r}",
        "J": f"H{r}+I{r}",
        "K": f"MIN(E{r}*12,MAX({ages}))",
        "L": f"INDEX({x.column(development.name, development.value_label)},MATCH(K{r},{ages},0))",
        "M": f"J{r}*L{r}",
        "N": history("G"),
        "O": f"M{r}/N{r}*1000",
    }


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    styles, adjustment = w.styles, ctx.result.claims_adjustment
    n = ctx.claims_count
    first, last, total = L.CLAIMS_FIRST_ROW, L.claims_last_row(n), L.claims_total_row(n)
    w.title_block("O")
    w.ws.set_column("A:A", 12)
    w.ws.set_column("B:O", 14.5)
    w.ws.set_row(2, 30)
    w.merge(
        "A3:O3",
        f"Rows {first} to {last} hold the policy years and row {total} the totals. The overall adjusted loss rate "
        "is total adjusted ultimate claims divided by total historical turnover - not an average of the yearly rates.",
        styles("note"),
    )
    w.ws.set_row(3, 45)
    for column in ADJUSTMENT_COLUMNS:
        w.value(f"{column.letter}4", column.header, styles("header"))

    for offset, row in enumerate(adjustment.rows):
        r = first + offset
        formulas = column_formulas(ctx, r)
        for column in ADJUSTMENT_COLUMNS:
            w.formula(f"{column.letter}{r}", formulas[column.letter], getattr(row, column.field), styles("calc", column.fmt))

    totals_style = {"bold": True, "top": 2, "top_color": NAVY}
    w.value(f"A{total}", "Total", styles("label", **totals_style))
    for column in ADJUSTMENT_COLUMNS[1:]:
        cell = f"{column.letter}{total}"
        if not column.total:
            w.value(cell, None, styles("label", **totals_style))
        elif column.letter == "O":
            w.formula(cell, f"M{total}/N{total}*1000", adjustment.totals.adjusted_loss_rate, styles("calc", "rate", **totals_style))
        else:
            expected = getattr(adjustment.totals, column.field)
            w.formula(cell, f"SUM({column.letter}{first}:{column.letter}{last})", expected, styles("calc", column.fmt, **totals_style))

    w.red_when(f"A{first}:O{total}", f"ISERROR(A{first})")
    w.ws.conditional_format(f"O{first}:O{last}", {"type": "data_bar", "bar_color": CHART_BLUE, "bar_solid": True})
    w.ws.freeze_panes(4, 1)

    legend_row = total + 2
    w.section(f"A{legend_row}:O{legend_row}", f"Column formulas (row {first} shown)")
    for offset, (column, formula) in enumerate(column_formulas(ctx, first).items(), start=legend_row + 1):
        header = next(c.header for c in ADJUSTMENT_COLUMNS if c.letter == column)
        w.merge(f"A{offset}:C{offset}", f"{column} · {header}", styles("plain", bold=True, font_color=NAVY))
        w.merge(f"D{offset}:O{offset}", "=" + formula, styles("formula"))
    totals_note = legend_row + len(ADJUSTMENT_COLUMNS) + 1
    w.merge(f"A{totals_note}:C{totals_note}", f"Row {total} · Totals", styles("plain", bold=True, font_color=NAVY))
    w.merge(
        f"D{totals_note}:O{totals_note}",
        f"=SUM(B{first}:B{last}) for amounts; =M{total}/N{total}*1000 for the overall adjusted loss rate",
        styles("plain", font_color=MUTED),
    )
