"""2. Dashboard (Section 17): eight KPIs and four dynamic charts, all linked to the Pricing Engine."""

from __future__ import annotations

from xlsxwriter.utility import xl_col_to_name

from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.sheets.scenarios import driver_row, result_row
from rateriq.excel.styles import (
    CHART_BLUE,
    CHART_GREEN,
    CHART_GREY,
    CHART_LIGHT_BLUE,
    CHART_ORANGE,
    CHART_RED,
    FONT,
    GRID,
    MUTED,
    NAVY,
    NAVY_500,
)
from rateriq.excel.writer import SheetWriter
from rateriq.formatting import format_value, number, pct, signed_pct, year
from rateriq.web.presenters import _SCENARIO_CHART_LABELS as SCENARIO_CHART_LABELS
from rateriq.web.sheets import Sheet

CARD_COLUMNS = (("B", "C"), ("E", "F"), ("H", "I"), ("K", "L"))
CARD_ROWS = (5, 9)
DATA_COLUMN = "O"
CHART_SIZE = {"width": 520, "height": 310}


def _banner(ctx: BuildContext, w: SheetWriter) -> None:
    report = ctx.result.validation
    valid = "✔ VALID QUOTE — all validation checks passed."
    invalid_tail = " validation check(s) failed. Review the Risk Input sheet before issuing the quotation."
    expected = valid if report.is_valid else f"✖ INVALID QUOTE — {report.error_count}{invalid_tail}"
    w.ws.set_row(2, 24)
    w.merge_formula(
        "B3:L3",
        f'IF({L.pricing("quote_status")}="VALID","{valid}","✖ INVALID QUOTE — "&'
        f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")&"{invalid_tail}")',
        expected,
        w.styles("plain", bold=True, font_size=12, align="center", border=1, border_color=GRID),
    )
    for status, fmt in (("VALID", w.ok_format), ("INVALID", w.error_format)):
        w.ws.conditional_format(
            "B3", {"type": "formula", "criteria": f'={L.pricing("quote_status")}="{status}"', "format": fmt}
        )


def _kpis(ctx: BuildContext, w: SheetWriter) -> None:
    styles, risk, p = w.styles, ctx.inputs.risk_input, ctx.result.pricing
    trades = ctx.reference.trade_rates
    trade = trades.find(risk.trade_code)
    trade_key = x.lookup_text(L.risk("trade_code"), trades.name, trades.key_label, trades.key_label)
    industry = x.lookup_text(L.risk("trade_code"), trades.name, trades.key_label, trades.description_label)
    pe = L.pricing
    cards = [
        ("Customer Name", f'IF(TRIM({L.risk("customer_name")})="","—",{L.risk("customer_name")})',
         risk.customer_name or "—", None,
         f'{L.risk("policy_reference")}&IFERROR(" · "&{trade_key}&" "&{industry},"")',
         risk.policy_reference + (f" · {trade.key} {trade.description}" if trade else "")),
        ("Annual Turnover", L.risk("annual_turnover"), risk.annual_turnover or 0, "gbp",
         f'"Rating year "&IF(ISNUMBER({L.risk("rating_year")}),{L.risk("rating_year")},"#N/A")',
         f"Rating year {year(risk.rating_year)}"),
        ("Book Expected Claims Cost", pe("book_expected_claims"), p.book_expected_claims, "gbp",
         f'{x.pct_text(pe("book_credibility"))}&" credibility weight"', f"{pct(p.book_credibility)} credibility weight"),
        ("Experience Expected Claims Cost", pe("experience_expected_claims"), p.experience_expected_claims, "gbp",
         f'{x.pct_text(pe("experience_credibility"))}&" credibility weight"',
         f"{pct(p.experience_credibility)} credibility weight"),
        ("Blended Expected Claims Cost", pe("blended_expected_claims"), p.blended_expected_claims, "gbp",
         None, "Credibility-weighted"),
        ("Technical Premium", pe("technical_premium"), p.technical_premium, "gbp2",
         f'"Expenses "&{x.pct_text(pe("expense_ratio"))}&" · profit "&{x.pct_text(pe("profit_ratio"))}',
         f"Expenses {pct(p.expense_ratio)} · profit {pct(p.profit_ratio)}"),
        ("Final Quoted Premium", pe("final_quoted_premium"), p.final_quoted_premium, "gbp2",
         f'IF({pe("quote_status")}="VALID","VALID","INVALID – not for issue")&" · UW adj. "&'
         f'{x.signed_pct_text(pe("underwriter_adjustment"))}',
         f"{'VALID' if p.quote_valid else 'INVALID – not for issue'} · UW adj. {signed_pct(p.underwriter_adjustment)}"),
        ("Expected Loss Ratio", pe("expected_loss_ratio"), p.expected_loss_ratio, "pct",
         f'"Premium rate "&FIXED({pe("premium_rate")},4)&" per £1,000"',
         f"Premium rate {number(p.premium_rate, 4)} per £1,000"),
    ]
    for index, (label, formula, expected, kind, sub_formula, sub_expected) in enumerate(cards):
        first, last = CARD_COLUMNS[index % 4]
        top = CARD_ROWS[index // 4]
        highlight = label == "Final Quoted Premium"
        ink, muted, fill = ("#FFFFFF", "#D9E1F2", NAVY) if highlight else (NAVY, MUTED, "#FFFFFF")
        edge = {"left": 5, "left_color": CHART_GREEN if highlight else NAVY_500, "right": 1, "right_color": GRID}
        edge.update(align="left", indent=1)
        w.merge(f"{first}{top}:{last}{top}", label.upper(),
                styles("plain", font_size=8, bold=True, font_color=muted, bg_color=fill, top=1, top_color=GRID, **edge))
        value_format = styles("plain", kind, font_size=17, bold=True, font_color=ink, bg_color=fill, **edge)
        w.merge_formula(f"{first}{top + 1}:{last}{top + 1}", formula, expected, value_format)
        sub_format = styles("plain", font_size=8, font_color=muted, bg_color=fill, bottom=1, bottom_color=GRID, **edge)
        if sub_formula:
            w.merge_formula(f"{first}{top + 2}:{last}{top + 2}", sub_formula, sub_expected, sub_format)
        else:
            w.merge(f"{first}{top + 2}:{last}{top + 2}", sub_expected, sub_format)
        w.ws.set_row(top, 30)
    for top in CARD_ROWS:
        w.red_when(f"B{top + 1}:L{top + 1}", f"ISERROR(B{top + 1})")


def _chart_data(ctx: BuildContext, w: SheetWriter) -> dict[str, tuple[int, int]]:
    """Linked helper ranges feeding the charts (columns O:U). Returns block -> (first row, last row)."""
    styles, p, result = w.styles, ctx.result.pricing, ctx.result
    col = lambda offset: xl_col_to_name(15 + offset - 1)  # noqa: E731 - 1 -> "O"
    head, cell_fmt = styles("header"), lambda kind=None: styles("calc", kind)  # noqa: E731
    w.section("O4:U4", "Chart data (linked cells that feed the charts)")
    blocks: dict[str, tuple[int, int]] = {}

    top = 6
    for offset, header in enumerate(("Rating basis", "Expected claims"), start=1):
        w.value(f"{col(offset)}{top}", header, head)
    pe = L.pricing
    rows = [
        (f'"Book rating ("&{x.pct_text(pe("book_credibility"), 0)}&")"', f"Book rating ({pct(p.book_credibility, 0)})",
         pe("book_expected_claims"), p.book_expected_claims),
        (f'"Experience rating ("&{x.pct_text(pe("experience_credibility"), 0)}&")"',
         f"Experience rating ({pct(p.experience_credibility, 0)})", pe("experience_expected_claims"),
         p.experience_expected_claims),
        (None, "Blended", pe("blended_expected_claims"), p.blended_expected_claims),
    ]
    for r, (label_formula, label, value, expected) in enumerate(rows, start=top + 1):
        if label_formula:
            w.formula(f"O{r}", label_formula, label, cell_fmt())
        else:
            w.value(f"O{r}", label, cell_fmt())
        w.formula(f"P{r}", f"IFERROR({value},0)", expected or 0.0, cell_fmt("gbp"))
    blocks["book"] = (top + 1, top + len(rows))

    top = blocks["book"][1] + 2
    for offset, header in enumerate(
        ("Policy year", "Incurred claims", "Adjusted ultimate", "Adjusted loss rate", "Adjusted book rate"), start=1
    ):
        w.value(f"{col(offset)}{top}", header, head)
    for offset, row in enumerate(result.claims_adjustment.rows):
        r, source = top + 1 + offset, L.CLAIMS_FIRST_ROW + offset
        adjusted = lambda column: x.ref(L.CLAIMS_ADJUSTMENT, f"${column}${source}")  # noqa: E731
        w.formula(f"O{r}", f'IFERROR({adjusted("A")}&"","#N/A")', format_value(row.policy_year, "year"), cell_fmt())
        w.formula(f"P{r}", adjusted("B"), row.original_incurred, cell_fmt("gbp"))
        w.formula(f"Q{r}", f"IFERROR({adjusted('M')},0)", row.adjusted_ultimate or 0.0, cell_fmt("gbp"))
        w.formula(f"R{r}", f"IFERROR({adjusted('O')},0)", row.adjusted_loss_rate or 0.0, cell_fmt("rate"))
        w.formula(f"S{r}", f"IFERROR({L.book('adjusted_book_rate')},0)", result.book.adjusted_book_rate or 0.0, cell_fmt("rate"))
    blocks["trend"] = (top + 1, top + len(result.claims_adjustment.rows))

    top = blocks["trend"][1] + 2
    headers = ("Scenario", "Quoted premium", "Difference", "Base case", "Higher premium", "Lower premium", "Unchanged")
    for offset, header in enumerate(headers, start=1):
        w.value(f"{col(offset)}{top}", header, head)
    labels = _scenario_label_formulas(ctx)
    for index, s in enumerate(result.scenarios):
        r = top + 1 + index
        source = result_row(index)
        if s.key in labels:
            w.formula(f"O{r}", labels[s.key], SCENARIO_CHART_LABELS[s.key], cell_fmt())
        else:
            w.value(f"O{r}", SCENARIO_CHART_LABELS[s.key], cell_fmt())
        w.formula(f"P{r}", x.ref(L.SCENARIOS, f"$I${source}"), s.quoted_premium, cell_fmt("gbp"))
        w.formula(f"Q{r}", x.ref(L.SCENARIOS, f"$J${source}"), s.premium_difference, cell_fmt("signed_gbp"))
        # One series per colour: each scenario has a value in exactly one series and #N/A (not plotted) elsewhere.
        if s.key == "base":
            split = {"R": (f"P{r}", s.quoted_premium), "S": ("NA()", None), "T": ("NA()", None), "U": ("NA()", None)}
        else:
            difference = s.premium_difference
            split = {
                "R": ("NA()", None),
                "S": (f"IF(Q{r}>0.005,P{r},NA())", s.quoted_premium if difference > 0.005 else None),
                "T": (f"IF(Q{r}<-0.005,P{r},NA())", s.quoted_premium if difference < -0.005 else None),
                "U": (f"IF(ABS(Q{r})<=0.005,P{r},NA())", s.quoted_premium if abs(difference) <= 0.005 else None),
            }
        for column, (formula, expected) in split.items():
            w.formula(f"{column}{r}", formula, expected, styles("calc", "gbp", font_color=MUTED))
    blocks["scenarios"] = (top + 1, top + len(result.scenarios))

    top = blocks["scenarios"][1] + 2
    for offset, header in enumerate(("Component", "Start", "End", "Base (no fill)", "Value"), start=1):
        w.value(f"{col(offset)}{top}", header, head)
    technical, expense_ratio, profit_ratio, final = (
        pe("technical_premium"), pe("expense_ratio"), pe("profit_ratio"), pe("final_quoted_premium")
    )
    tech = p.technical_premium
    claims_part = tech - tech * p.expense_ratio - tech * p.profit_ratio
    first = top + 1
    components = [
        ("Expected Claims", None, 0.0, f"{technical}-{technical}*{expense_ratio}-{technical}*{profit_ratio}", claims_part),
        ("Expenses", f"Q{first}", claims_part, f"Q{first}+{technical}*{expense_ratio}", claims_part + tech * p.expense_ratio),
        ("Profit", f"Q{first + 1}", claims_part + tech * p.expense_ratio, technical, tech),
        ("Technical Premium", None, 0.0, technical, tech),
        ("UW Adjustment", technical, tech, final, p.final_quoted_premium),
        ("Final Premium", None, 0.0, final, p.final_quoted_premium),
    ]
    for r, (label, start_formula, start, end_formula, end) in enumerate(components, start=first):
        w.value(f"O{r}", label, cell_fmt())
        if start_formula:
            w.formula(f"P{r}", start_formula, start, cell_fmt("gbp"))
        else:
            w.value(f"P{r}", 0, cell_fmt("gbp"))
        w.formula(f"Q{r}", end_formula, end, cell_fmt("gbp"))
        w.formula(f"R{r}", f"MIN(P{r},Q{r})", min(start, end), cell_fmt("gbp"))
        w.formula(f"S{r}", f"ABS(Q{r}-P{r})", abs(end - start), cell_fmt("gbp"))
    blocks["components"] = (first, first + len(components) - 1)
    w.ws.set_column("N:N", 3)
    w.ws.set_column("O:O", 26)
    w.ws.set_column("P:U", 15)
    return blocks


def _scenario_label_formulas(ctx: BuildContext) -> dict[str, str]:
    rows = {run.definition.key: driver_row(index) for index, run in enumerate(ctx.runs)}
    driver = lambda column, key: x.ref(L.SCENARIOS, f"${column}${rows[key]}")  # noqa: E731
    return {
        "deductible_25k": f'"Deductible £"&({driver("E", "deductible_25k")}/1000)&"k"',
        "deductible_1k": f'"Deductible £"&({driver("E", "deductible_1k")}/1000)&"k"',
        "limit_10m": f'"Limit £"&({driver("D", "limit_10m")}/1000000)&"m"',
        "adverse_claims": f'"Adverse Claims +"&ROUND({driver("F", "adverse_claims")}*100,6)&"%"',
        "higher_inflation": f'"Inflation +"&ROUND({driver("G", "higher_inflation")}*100,6)&" pts"',
    }


def _range(sheet: str, column: str, rows: tuple[int, int]) -> str:
    return f"={x.quote_sheet(sheet)}!${column}${rows[0]}:${column}${rows[1]}"


def _charts(ctx: BuildContext, w: SheetWriter, blocks: dict[str, tuple[int, int]]) -> None:
    workbook, sheet = ctx.workbook, w.name
    title_font = {"name": FONT, "size": 11, "bold": True, "color": NAVY}
    axis_font = {"name": FONT, "size": 9}
    money_axis = {"num_format": '"£"#,##0', "num_font": axis_font, "major_gridlines": {"visible": True, "line": {"color": "#E5E9F0"}}}

    def style(chart, title: str, legend: bool = True) -> None:
        chart.set_title({"name": title, "name_font": title_font})
        chart.set_legend({"position": "bottom", "font": axis_font} if legend else {"none": True})
        chart.set_chartarea({"border": {"color": GRID}})
        chart.set_size(CHART_SIZE)

    book = workbook.add_chart({"type": "column"})
    book.add_series({
        "name": "Expected claims",
        "categories": _range(sheet, "O", blocks["book"]),
        "values": _range(sheet, "P", blocks["book"]),
        "points": [{"fill": {"color": colour}} for colour in (NAVY, CHART_BLUE, CHART_GREEN)],
        "data_labels": {"value": True, "num_format": '"£"#,##0', "font": axis_font},
        "gap": 60,
    })
    book.set_y_axis({**money_axis, "min": 0})
    book.set_x_axis({"num_font": axis_font})
    style(book, "Book Rating vs Experience Rating", legend=False)

    trend = workbook.add_chart({"type": "column"})
    for column, name, colour in (("P", "Incurred claims", CHART_LIGHT_BLUE), ("Q", "Adjusted ultimate claims", NAVY)):
        trend.add_series({
            "name": name,
            "categories": _range(sheet, "O", blocks["trend"]),
            "values": _range(sheet, column, blocks["trend"]),
            "fill": {"color": colour},
            "gap": 80,
        })
    rates = workbook.add_chart({"type": "line"})
    rates.add_series({
        "name": "Adjusted loss rate (per £1,000)",
        "categories": _range(sheet, "O", blocks["trend"]),
        "values": _range(sheet, "R", blocks["trend"]),
        "y2_axis": True,
        "line": {"color": CHART_ORANGE, "width": 2.25},
        "marker": {"type": "circle", "size": 6, "fill": {"color": CHART_ORANGE}, "border": {"color": CHART_ORANGE}},
    })
    rates.add_series({
        "name": "Adjusted book rate",
        "categories": _range(sheet, "O", blocks["trend"]),
        "values": _range(sheet, "S", blocks["trend"]),
        "y2_axis": True,
        "line": {"color": CHART_GREY, "width": 1.75, "dash_type": "dash"},
        "marker": {"type": "none"},
    })
    rates.set_y2_axis({"name": "Rate per £1,000 turnover", "name_font": axis_font, "num_font": axis_font, "min": 0, "num_format": "0.0"})
    trend.combine(rates)
    trend.set_y_axis({**money_axis, "min": 0})
    trend.set_x_axis({"num_font": axis_font})
    style(trend, "Historical Claims Trend")

    scenarios = workbook.add_chart({"type": "bar"})
    for column, name, colour in (
        ("R", "Base case", NAVY), ("S", "Higher premium", CHART_RED), ("T", "Lower premium", CHART_GREEN), ("U", "Unchanged", CHART_GREY)
    ):
        scenarios.add_series({
            "name": name,
            "categories": _range(sheet, "O", blocks["scenarios"]),
            "values": _range(sheet, column, blocks["scenarios"]),
            "fill": {"color": colour},
            "overlap": 100,
            "gap": 45,
        })
    scenarios.set_y_axis({"reverse": True, "crossing": "max", "num_font": axis_font})
    scenarios.set_x_axis({**money_axis, "min": 0})
    style(scenarios, "Scenario Premium Comparison")

    components = workbook.add_chart({"type": "column", "subtype": "stacked"})
    components.add_series({
        "name": "Base",
        "categories": _range(sheet, "O", blocks["components"]),
        "values": _range(sheet, "R", blocks["components"]),
        "fill": {"none": True},
        "border": {"none": True},
        "gap": 50,
    })
    components.add_series({
        "name": "Premium build-up",
        "categories": _range(sheet, "O", blocks["components"]),
        "values": _range(sheet, "S", blocks["components"]),
        "points": [{"fill": {"color": colour}} for colour in (NAVY, CHART_BLUE, CHART_BLUE, CHART_GREY, CHART_ORANGE, CHART_GREEN)],
        "data_labels": {
            "value": True, "num_format": '"£"#,##0', "position": "center",
            "font": {**axis_font, "bold": True, "color": "#FFFFFF"},
        },
    })
    components.set_y_axis({**money_axis, "min": 0})
    components.set_x_axis({"num_font": axis_font})
    style(components, "Premium Component Breakdown", legend=False)

    for chart, anchor in ((book, "B13"), (trend, "H13"), (scenarios, "B30"), (components, "H30")):
        w.ws.insert_chart(anchor, chart, {"x_offset": 2, "y_offset": 6, "object_position": 1})


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    w.title_block("M")
    for columns, width in {"A:A": 2, "B:C": 17, "D:D": 2, "E:F": 17, "G:G": 2, "H:I": 17, "J:J": 2, "K:L": 17, "M:M": 2}.items():
        w.ws.set_column(columns, width)
    _banner(ctx, w)
    _kpis(ctx, w)
    blocks = _chart_data(ctx, w)
    _charts(ctx, w, blocks)
    w.ws.print_area("A1:M47")
    w.ws.fit_to_pages(1, 1)
