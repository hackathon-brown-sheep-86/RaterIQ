"""9. Claims History (Section 9): five years of claims inputs with derived columns and totals."""

from __future__ import annotations

from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.styles import MUTED, NAVY
from rateriq.models.inputs import MAX_AMOUNT, MAX_COUNT, MAX_YEAR, MIN_YEAR
from rateriq.web.sheets import Sheet

HEADERS = (
    "Policy Year",
    "Claim Count",
    "Paid Claims",
    "Outstanding Claims",
    "Incurred Claims",
    "Large Claims",
    "Annual Turnover",
    "Claim Frequency (per £1m turnover)",
    "Average Claim Cost",
)
INPUTS = {  # column -> (ClaimYear field, number format, data validation)
    "A": ("policy_year", "year", {"validate": "integer", "criteria": "between", "minimum": MIN_YEAR, "maximum": MAX_YEAR}),
    "B": ("claim_count", "integer", {"validate": "integer", "criteria": "between", "minimum": -MAX_COUNT, "maximum": MAX_COUNT}),
    "C": ("paid_claims", "gbp", {"validate": "decimal", "criteria": "between", "minimum": -MAX_AMOUNT, "maximum": MAX_AMOUNT}),
    "D": ("outstanding_claims", "gbp", {"validate": "decimal", "criteria": "between", "minimum": -MAX_AMOUNT, "maximum": MAX_AMOUNT}),
    "F": ("large_claims", "gbp", {"validate": "decimal", "criteria": "between", "minimum": -MAX_AMOUNT, "maximum": MAX_AMOUNT}),
    "G": ("annual_turnover", "gbp", {"validate": "decimal", "criteria": "between", "minimum": -MAX_AMOUNT, "maximum": MAX_AMOUNT}),
}
LEGEND = (
    ("E · Incurred Claims", "=C5+D5", "Paid + Outstanding (large claims are already included)"),
    ("H · Claim Frequency", "=IFERROR(B5/G5*1000000,0)", "Claims per £1m turnover"),
    ("I · Average Claim Cost", "=IFERROR(E5/B5,0)", "Incurred claims per claim"),
)


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    styles, history = w.styles, ctx.result.claims_history
    n = ctx.claims_count
    first, last, total = L.CLAIMS_FIRST_ROW, L.claims_last_row(n), L.claims_total_row(n)
    w.title_block("L")
    w.ws.set_column("A:B", 13)
    w.ws.set_column("C:G", 17)
    w.ws.set_column("H:I", 18)
    w.ws.set_column("J:J", 2)
    w.ws.set_column("K:K", 34)
    w.ws.set_column("L:L", 16)
    w.ws.set_row(2, 30)
    w.merge(
        "A3:I3",
        "Large claims are a subset of incurred claims - they are never added to incurred claims again. "
        "Claims Adjustment splits incurred claims into attritional and large before trending.",
        styles("note"),
    )
    w.ws.set_row(3, 32)
    for index, header in enumerate(HEADERS):
        w.value(f"{'ABCDEFGHI'[index]}4", header, styles("header"))

    for offset, row in enumerate(history.rows):
        r = first + offset
        claim = ctx.inputs.claims_history[offset]
        for column, (field, kind, _rule) in INPUTS.items():
            w.value(f"{column}{r}", getattr(claim, field), styles("input", kind))
        w.formula(f"E{r}", f"C{r}+D{r}", row.incurred_claims, styles("calc", "gbp"))
        w.formula(f"H{r}", f"IFERROR(B{r}/G{r}*1000000,0)", row.claim_frequency, styles("calc", "decimal2"))
        w.formula(f"I{r}", f"IFERROR(E{r}/B{r},0)", row.average_claim_cost, styles("calc", "gbp"))
    for column, (field, _kind, rule) in INPUTS.items():
        label = HEADERS["ABCDEFGHI".index(column)]
        w.ws.data_validation(
            f"{column}{first}:{column}{last}",
            {**rule, "input_title": label[:32], "error_title": "Invalid entry", "error_message": f"{label} must be a number."},
        )

    t = history.totals
    totals_style = {"bold": True, "top": 2, "top_color": NAVY}
    w.value(f"A{total}", "Total", styles("label", **totals_style))
    sums = {"B": (t.claim_count, "integer"), "C": (t.paid_claims, "gbp"), "D": (t.outstanding_claims, "gbp"),
            "E": (t.incurred_claims, "gbp"), "F": (t.large_claims, "gbp"), "G": (t.annual_turnover, "gbp")}
    for column, (expected, kind) in sums.items():
        w.formula(f"{column}{total}", f"SUM({column}{first}:{column}{last})", expected, styles("calc", kind, **totals_style))
    w.formula(f"H{total}", f"IFERROR(B{total}/G{total}*1000000,0)", t.claim_frequency, styles("calc", "decimal2", **totals_style))
    w.formula(f"I{total}", f"IFERROR(E{total}/B{total},0)", t.average_claim_cost, styles("calc", "gbp", **totals_style))

    rating_year = L.risk("rating_year", absolute=True)
    w.red_when(f"E{first}:E{last}", f"$F{first}-$E{first}>{L.MONEY_TOLERANCE}")
    w.red_when(f"B{first}:D{last}", f"AND(ISNUMBER(B{first}),B{first}<0)")
    w.red_when(f"F{first}:F{last}", f"AND(ISNUMBER(F{first}),F{first}<0)")
    w.red_when(f"G{first}:G{last}", f"NOT(N($G{first})>0)")
    w.red_when(
        f"A{first}:A{last}",
        f"OR(ISBLANK($A{first}),COUNTIF($A${first}:$A${last},$A{first})>1,"
        f"AND(ISNUMBER({rating_year}),$A{first}>={rating_year}),"
        f"AND(ISNUMBER({rating_year}),$A{first}<{rating_year}-{L.CLAIMS_LOOKBACK}))",
    )
    w.ws.autofilter(f"A4:I{last}")
    w.ws.freeze_panes(4, 1)

    impact = [
        ("Experience loss rate (per £1,000)", L.experience("experience_loss_rate"), ctx.result.experience.experience_loss_rate, "rate"),
        ("Experience expected claims", L.experience("expected_claims"), ctx.result.experience.expected_claims, "gbp"),
        ("Final quoted premium", L.pricing("final_quoted_premium"), ctx.result.pricing.final_quoted_premium, "gbp2"),
        ("Quote status", L.pricing("quote_status"), ctx.result.pricing.quote_status, "text"),
    ]
    w.section("K4:L4", "Experience impact")
    for offset, (label, formula, expected, kind) in enumerate(impact, start=5):
        w.value(f"K{offset}", label, styles("label"))
        w.formula(f"L{offset}", formula, expected, styles("calc", kind, bold=label == "Quote status", align="right"))
    w.status_colours("L8", "VALID", "INVALID")

    legend_row = total + 2
    w.section(f"A{legend_row}:I{legend_row}", "Column formulas (row 5 shown)")
    for offset, (label, formula, meaning) in enumerate(LEGEND, start=legend_row + 1):
        w.merge(f"A{offset}:B{offset}", label, styles("plain", bold=True, font_color=NAVY))
        w.merge(f"C{offset}:D{offset}", formula, styles("formula"))
        w.merge(f"E{offset}:I{offset}", meaning, styles("plain", font_color=MUTED))
