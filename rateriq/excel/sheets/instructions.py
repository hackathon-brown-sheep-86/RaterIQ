"""1. Instructions: purpose, quick start, colour conventions, rating method and the worksheet map."""

from __future__ import annotations

from rateriq import __version__
from rateriq.config import APP_NAME, WORKBOOK_NAME
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.styles import (
    ASSUME_BG,
    ASSUME_BORDER,
    CALC_BG,
    CALC_BORDER,
    ERROR_BG,
    ERROR_INK,
    INPUT_BG,
    INPUT_BORDER,
    MUTED,
    NAVY,
    REF_BG,
    REF_BORDER,
)
from rateriq.web.sheets import KIND_LABELS, SHEETS, Sheet

QUICK_START = (
    ("risk-input", "Enter the risk - blue cells are editable and the dropdowns list the rating-table values."),
    ("claims-history", "Review or edit the five years of claims experience."),
    ("claims-adjustment", "Follow the calculation through Claims Adjustment, Experience Rating, Book Rating and the Pricing Engine."),
    ("scenario-analysis", "Compare the eight what-if scenarios; yellow scenario drivers are editable assumptions."),
    ("quote-summary", "Issue the quotation once every validation check passes."),
)
COLOURS = (
    ({"bg_color": NAVY, "font_color": "#FFFFFF", "bold": True}, "Dark navy", "Worksheet titles"),
    ({"bg_color": INPUT_BG, "border": 1, "border_color": INPUT_BORDER}, "Light blue", "Editable inputs"),
    ({"bg_color": CALC_BG, "border": 1, "border_color": CALC_BORDER}, "Light green", "Calculated values - do not overwrite"),
    ({"bg_color": REF_BG, "border": 1, "border_color": REF_BORDER}, "Light grey", "Reference (rating) tables"),
    ({"bg_color": ASSUME_BG, "border": 1, "border_color": ASSUME_BORDER}, "Yellow", "Assumptions"),
    ({"bg_color": ERROR_BG, "font_color": ERROR_INK, "bold": True}, "Red", "Validation errors (conditional formatting)"),
)
METHOD = (
    ("Book expected claims", "Trade base rate × territory × limit × deductible × risk factors × turnover ÷ 1,000"),
    ("Experience expected claims", "Adjusted loss rate (inflated, developed claims ÷ historical turnover × 1,000) × turnover ÷ 1,000"),
    ("Blended expected claims", "Book × book credibility + experience × experience credibility"),
    ("Technical premium", "Blended claims ÷ (1 − expense ratio − profit ratio)"),
    ("Final quoted premium", "Technical premium × (1 + underwriter adjustment) - valid only when every validation check passes"),
)
FLOW = (
    "Risk Input → Rating Tables → Book Rating   ·   Claims History → Inflation & Development → Claims Adjustment → "
    "Experience Rating   ·   both → Pricing Engine → Scenario Analysis · Dashboard · Quote Summary"
)


def _link(sheet: Sheet) -> str:
    return f"internal:'{sheet.title}'!A1"


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    styles, p = w.styles, ctx.result.pricing
    w.title_block("E")
    for columns, width in {"A:A": 2, "B:B": 8, "C:C": 28, "D:D": 22, "E:E": 100}.items():
        w.ws.set_column(columns, width)
    body = styles("plain", text_wrap=True, valign="top")
    link = styles("link")
    by_slug = {s.slug: s for s in SHEETS}

    w.section("B4:E4", "Purpose")
    w.merge(
        "B5:E5",
        f"{WORKBOOK_NAME}.xlsx is a Public Liability pricing rater combining rating tables, underwriting inputs, "
        "historical claims, claims adjustment, experience rating, book rating, technical premium calculation, "
        "scenario analysis and a final quotation. Every worksheet is connected by native Excel formulas and "
        "recalculates automatically when an input changes. It replicates the RaterIQ Python rater cell for cell.",
        body,
    )
    w.ws.set_row(4, 46)
    w.merge(
        "B6:E6",
        "All rates and claims are synthetic. This model is for demonstration only and must not be treated as an "
        "actuarially approved pricing tool.",
        styles("assume", text_wrap=True),
    )
    w.ws.set_row(5, 30)

    w.section("B8:E8", "Quick start")
    for r, (slug, text) in enumerate(QUICK_START, start=9):
        w.value(f"B{r}", r - 8, styles("plain", bold=True, align="center", font_color=NAVY))
        target = by_slug[slug]
        w.ws.write_url(f"C{r}", _link(target), link, string=target.title, tip=f"Go to {target.title}")
        w.merge(f"D{r}:E{r}", text, body)

    w.section("B15:E15", "Colour conventions")
    for r, (props, name, meaning) in enumerate(COLOURS, start=16):
        w.value(f"B{r}", "", styles("plain", **props))
        w.value(f"C{r}", name, styles("plain", bold=True))
        w.merge(f"D{r}:E{r}", meaning, body)

    w.section("B23:E23", "Rating method")
    for r, (step, formula) in enumerate(METHOD, start=24):
        w.merge(f"B{r}:C{r}", step, styles("plain", bold=True, font_color=NAVY))
        w.merge(f"D{r}:E{r}", formula, body)

    w.section("B30:E30", "Calculation flow")
    w.merge("B31:E31", FLOW, body)
    w.ws.set_row(30, 30)

    w.section("B33:E33", "Worksheet map")
    for column, title in zip("BCDE", ("#", "Worksheet", "Type", "Purpose")):
        w.value(f"{column}34", title, styles("header"))
    for r, target in enumerate(SHEETS, start=35):
        w.value(f"B{r}", target.number, styles("label", align="center"))
        w.ws.write_url(f"C{r}", _link(target), styles("link", border=1, border_color="#D5DBE5"), string=target.title)
        w.value(f"D{r}", KIND_LABELS[target.kind], styles("label", font_color=MUTED))
        w.value(f"E{r}", target.summary, styles("label", text_wrap=True))

    top = 35 + len(SHEETS) + 1
    w.section(f"B{top}:E{top}", "Current quote")
    passed = len(ctx.result.validation.checks) - ctx.result.validation.error_count
    rows = [
        ("Quote status", L.pricing("quote_status"), p.quote_status, None),
        ("Final quoted premium", L.pricing("final_quoted_premium"), p.final_quoted_premium, "gbp2"),
        ("Validation checks passed", f'COUNTIF({L.VALIDATION_CHECKS},"PASS")&"/"&ROWS({L.VALIDATION_CHECKS})',
         f"{passed}/{len(ctx.result.validation.checks)}", None),
    ]
    for r, (label, formula, expected, kind) in enumerate(rows, start=top + 1):
        w.merge(f"B{r}:C{r}", label, styles("label", bold=True))
        w.formula(f"D{r}", formula, expected, styles("calc", kind, bold=True, align="center"))
    w.status_colours(f"D{top + 1}", "VALID", "INVALID")
    note = top + len(rows) + 2
    w.merge(
        f"B{note}:E{note}",
        f"Generated by {APP_NAME} v{__version__} from the same rating tables, claims data and logic as the Python "
        "rater (python -m rateriq.excel). Regenerate the workbook after changing rateriq/data/*.json.",
        styles("note"),
    )
    w.ws.set_portrait()
