"""17. Quote Summary (Section 18): the underwriting quotation.

Every pricing value links directly to the Pricing Engine - nothing is recalculated here. The
underwriting commentary is rebuilt by formulas from the same nine candidate notes as the web
rater (hidden column H) and compacted so that notes that do not apply leave no gaps.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from rateriq.engine.commentary import COMMENTARY_SLOTS, build_commentary, commentary_notes
from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.styles import GRID, MUTED, NAVY
from rateriq.excel.writer import SheetWriter
from rateriq.formatting import gbp, pct, uk_date
from rateriq.web.sheets import Sheet

BAR_LENGTH = 20
VALID_BANNER = "✔ VALID QUOTE – all validation checks passed."
NO_ISSUES = "None – all validation checks passed."
COMMENTARY_ROW = 35


def excel_round(value: float) -> int:
    """ROUND(value, 0) as Excel does it (halves away from zero)."""
    return int(Decimal(repr(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def credibility_bar(credibility: float) -> str:
    filled = excel_round(max(0.0, min(1.0, credibility)) * BAR_LENGTH)
    return "█" * filled + "░" * (BAR_LENGTH - filled)


def _text_or_dash(cell: str) -> str:
    return f'IF(TRIM({cell})="","—",{cell})'


def _number_or_na(cell: str) -> str:
    return f"IF(ISBLANK({cell}),NA(),{cell})"


def _commentary_formulas(ctx: BuildContext) -> list[str]:
    n, trades = ctx.claims_count, ctx.reference.trade_rates
    pe, br, er = L.pricing, L.book, L.experience
    years = L.claims_range(L.CLAIMS_HISTORY, "A", n)
    failures = f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")'
    code = L.risk("trade_code")
    industry = x.lookup_text(code, trades.name, trades.key_label, trades.description_label)
    trade_key = x.lookup_text(code, trades.name, trades.key_label, trades.key_label)
    relativity = f"{er('experience_loss_rate')}/{br('adjusted_book_rate')}-1"

    def history(column: str, row: int) -> str:
        return x.ref(L.CLAIMS_HISTORY, f"${column}${row}")

    large_items = (
        (f"{history('F', r)}>0", f'{x.gbp_text(history("F", r))}&" in "&IF(ISBLANK({history("A", r)}),"None",{history("A", r)}&"")')
        for r in range(L.CLAIMS_FIRST_ROW, L.claims_last_row(n) + 1)
    )
    adjustment = pe("underwriter_adjustment")
    return [
        f'IF({failures}=0,"All input validation checks passed - the quotation is valid for issue.",'
        f'{failures}&" validation check(s) failed - the quotation is NOT valid and must not be issued until they are resolved.")',
        f'IF(ISNUMBER({br("adjusted_book_rate")}),"Book rating: "&{industry}&" ("&{trade_key}&") base rate of "&'
        f'FIXED({br("trade_base_rate")},2)&" per £1,000 turnover, adjusted to "&FIXED({br("adjusted_book_rate")},4)&'
        f'" for territory, limit, deductible and risk management, giving book expected claims of "&'
        f'{x.gbp_text(br("expected_claims"))}&".","Book rating is incomplete because one or more rating factors could not be found.")',
        f'IF(AND(COUNT({years})>0,ISNUMBER({er("adjusted_ultimate_claims")})),"Experience rating: "&COUNT({years})&'
        f'" years of claims ("&MIN({years})&"-"&MAX({years})&") with incurred claims of "&{x.gbp_text(er("historical_incurred"))}&'
        f'", trended and developed to adjusted ultimate claims of "&{x.gbp_text(er("adjusted_ultimate_claims"))}&'
        f'" - an adjusted loss rate of "&FIXED({er("experience_loss_rate")},4)&" per £1,000 turnover.","")',
        f'IF(ISNUMBER({br("adjusted_book_rate")}),IF(AND({br("adjusted_book_rate")}<>0,{er("experience_loss_rate")}<>0),'
        f'IF(ABS({relativity})<0.0005,"Claims experience is in line with the adjusted book rate.",'
        f'"Claims experience is "&{x.pct_text(f"ABS({relativity})")}&" "&IF({relativity}>0,"worse","better")&'
        f'" than the adjusted book rate."),""),"")',
        f'IF(COUNTIF({L.claims_range(L.CLAIMS_HISTORY, "F", n)},">0")>0,"Large claims ("&{x.join(large_items)}&'
        f'") are trended separately at the large-claims inflation rate.","")',
        f'"Credibility weighting of "&{x.pct_text(pe("experience_credibility"), 0)}&" experience and "&'
        f'{x.pct_text(pe("book_credibility"), 0)}&" book gives blended expected claims of "&'
        f'{x.or_na(x.gbp_text(pe("blended_expected_claims")))}&"."',
        f'"Technical premium of "&{x.gbp_text(pe("technical_premium"), 2)}&" loads blended claims for a "&'
        f'{x.pct_text(pe("expense_ratio"))}&" expense ratio and "&{x.pct_text(pe("profit_ratio"))}&" target profit."',
        f'IF({adjustment}>0,"An underwriter loading of "&{x.pct_text(adjustment)}&" has been applied.",'
        f'IF({adjustment}<0,"An underwriter discount of "&{x.pct_text("-" + adjustment)}&" has been applied.",'
        f'"No underwriter adjustment has been applied."))',
        f'"Expected loss ratio "&{x.pct_text(pe("expected_loss_ratio"))}&"; premium rate "&'
        f'FIXED({pe("premium_rate")},4)&" per £1,000 turnover."',
    ]


def _pairs(w: SheetWriter, label_column: str, value_column: str, first_row: int, rows: list[tuple]) -> None:
    styles = w.styles
    for r, (label, formula, expected, kind, *extra) in enumerate(rows, start=first_row):
        props = {"bottom": 1, "bottom_color": "#EEF1F5", **(extra[0] if extra else {})}
        w.value(f"{label_column}{r}", label, styles("plain", **{"font_color": MUTED, **props}))
        value_format = styles("plain", kind, **{"bold": True, "align": "right", **props})
        w.formula(f"{value_column}{r}", formula, expected, value_format)
        w.red_when(f"{value_column}{r}", f"ISERROR({value_column}{r})")


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    styles, risk, p, report = w.styles, ctx.inputs.risk_input, ctx.result.pricing, ctx.result.validation
    trades = ctx.reference.trade_rates
    trade = trades.find(risk.trade_code)
    pe, ri = L.pricing, L.risk
    w.title_block("F")
    w.ws.set_portrait()
    w.ws.fit_to_pages(1, 1)
    w.ws.print_area("A1:F48")
    w.ws.center_horizontally()
    for columns, width in {"A:A": 2, "B:B": 30, "C:C": 24, "D:D": 3, "E:E": 26, "F:F": 30, "G:G": 2}.items():
        w.ws.set_column(columns, width)
    w.ws.set_column("H:H", 100, None, {"hidden": True})

    muted = styles("plain", font_color=MUTED)
    w.value("B4", "RATERIQ UNDERWRITING", styles("plain", font_size=8, bold=True, font_color=MUTED))
    w.merge("B5:C5", "Public Liability Quotation", styles("plain", font_size=18, bold=True, font_color=NAVY))
    w.ws.set_row(4, 28)
    w.merge_formula("B6:C6", _text_or_dash(ri("customer_name")), risk.customer_name or "—", styles("plain", font_size=13, bold=True))
    header_value = styles("plain", bold=True, align="right")
    w.value("E4", "Quote reference", muted)
    w.formula("F4", _text_or_dash(ri("policy_reference")), risk.policy_reference or "—", header_value)
    w.value("E5", "Prepared", muted)
    w.formula("F5", "TODAY()", date.today(), styles("plain", "date", bold=True, align="right"))
    w.value("E6", "Quote status", muted)
    w.formula("F6", pe("quote_status"), p.quote_status, styles("plain", bold=True, align="center"))
    w.status_colours("F6", "VALID", "INVALID")
    for column in "BCDEF":
        w.value(f"{column}7", None, styles("plain", bottom=5, bottom_color=NAVY))

    invalid_text = f"✖ NOT VALID – this quotation must not be issued ({report.error_count} validation check(s) failed)."
    w.ws.set_row(7, 24)
    w.merge_formula(
        "B8:F8",
        f'IF({pe("quote_status")}="VALID","{VALID_BANNER}","✖ NOT VALID – this quotation must not be issued ("&'
        f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")&" validation check(s) failed).")',
        VALID_BANNER if p.quote_valid else invalid_text,
        styles("plain", bold=True, align="center", border=1, border_color=GRID),
    )
    for status, fmt in (("VALID", w.ok_format), ("INVALID", w.error_format)):
        w.ws.conditional_format("B8", {"type": "formula", "criteria": f'={pe("quote_status")}="{status}"', "format": fmt})

    w.section("B10:C10", "Customer information")
    w.section("E10:F10", "Policy details")
    industry = x.lookup_text(ri("trade_code"), trades.name, trades.key_label, trades.description_label)
    _pairs(w, "B", "C", 11, [
        ("Customer", _text_or_dash(ri("customer_name")), risk.customer_name or "—", None),
        ("Business type", _text_or_dash(ri("business_type")), risk.business_type or "—", None),
        ("Trade", f'{ri("trade_code")}&IFERROR(" – "&{industry},"")',
         risk.trade_code + (f" – {trade.description}" if trade else ""), None),
        ("Territory", _text_or_dash(ri("territory")), risk.territory or "—", None),
        ("New / renewal", _text_or_dash(ri("transaction_type")), risk.transaction_type or "—", None),
        ("Annual turnover", _number_or_na(ri("annual_turnover")), risk.annual_turnover, "gbp"),
        ("Employees", _number_or_na(ri("number_of_employees")), risk.number_of_employees, "integer"),
        ("Annual payroll", _number_or_na(ri("annual_payroll")), risk.annual_payroll, "gbp"),
        ("Locations", _number_or_na(ri("number_of_locations")), risk.number_of_locations, "integer"),
    ])
    start, end = ri("policy_start_date"), ri("policy_end_date")
    period = f'IF(ISNUMBER({start}),{x.date_text(start)},"—")&" to "&IF(ISNUMBER({end}),{x.date_text(end)},"—")'
    _pairs(w, "E", "F", 11, [
        ("Policy reference", _text_or_dash(ri("policy_reference")), risk.policy_reference or "—", None),
        ("Product", f'{ri("product")}&""', risk.product, None),
        ("Period of insurance", period,
         f"{uk_date(risk.policy_start_date) or '—'} to {uk_date(risk.policy_end_date) or '—'}", None),
        ("Rating year", _number_or_na(ri("rating_year")), risk.rating_year, "year"),
    ])
    w.section("E16:F16", "Coverage")
    _pairs(w, "E", "F", 17, [
        ("Limit of indemnity", _number_or_na(ri("limit_of_indemnity")), risk.limit_of_indemnity, "gbp"),
        ("Deductible", _number_or_na(ri("deductible")), risk.deductible, "gbp"),
        ("Coverage territory", _text_or_dash(ri("coverage_territory")), risk.coverage_territory or "—", None),
        ("Risk quality", _text_or_dash(ri("risk_quality")), risk.risk_quality or "—", None),
    ])

    w.section("B22:C22", "Pricing results")
    total = {"top": 1, "top_color": NAVY}
    final = {"top": 2, "top_color": NAVY, "bottom": 2, "bottom_color": NAVY, "font_size": 12, "font_color": NAVY}
    _pairs(w, "B", "C", 23, [
        ("Book expected claims", pe("book_expected_claims"), p.book_expected_claims, "gbp2"),
        ("Experience expected claims", pe("experience_expected_claims"), p.experience_expected_claims, "gbp2"),
        ("Blended expected claims", pe("blended_expected_claims"), p.blended_expected_claims, "gbp2"),
        ("Expense ratio", pe("expense_ratio"), p.expense_ratio, "pct"),
        ("Target profit ratio", pe("profit_ratio"), p.profit_ratio, "pct"),
        ("Technical premium", pe("technical_premium"), p.technical_premium, "gbp2", total),
        ("Underwriter adjustment", pe("underwriter_adjustment"), p.underwriter_adjustment, "signed_pct"),
        ("Final quoted premium", pe("final_quoted_premium"), p.final_quoted_premium, "gbp2", final),
        ("Expected loss ratio", pe("expected_loss_ratio"), p.expected_loss_ratio, "pct"),
        ("Premium rate per £1,000 turnover", pe("premium_rate"), p.premium_rate, "rate"),
    ])
    w.ws.set_row(29, 22)

    w.section("E22:F22", "Credibility weighting")
    share = f"ROUND(MAX(0,MIN(1,{pe('experience_credibility')}))*{BAR_LENGTH},0)"
    w.merge_formula(
        "E23:F23",
        f'REPT("█",{share})&REPT("░",{BAR_LENGTH}-{share})',
        credibility_bar(p.experience_credibility),
        styles("plain", font_name="Consolas", font_size=12, font_color="#5B9BD5", align="center"),
    )
    _pairs(w, "E", "F", 24, [
        ("Experience rating (█)", f'{x.pct_text(pe("experience_credibility"))}&" × "&{x.gbp_text(pe("experience_expected_claims"))}',
         _weight(p.experience_credibility, p.experience_expected_claims), None),
        ("Book rating (░)", f'{x.pct_text(pe("book_credibility"))}&" × "&{x.or_na(x.gbp_text(pe("book_expected_claims")))}',
         _weight(p.book_credibility, p.book_expected_claims), None),
        ("Blended expected claims", pe("blended_expected_claims"), p.blended_expected_claims, "gbp"),
    ])

    w.section("B34:F34", "Underwriting commentary")
    notes, shown = commentary_notes(ctx.result, ctx.reference), build_commentary(ctx.result, ctx.reference)
    w.value("H34", "Commentary workings (candidate notes; blank where a note does not apply)", styles("section"))
    helper = f"$H${COMMENTARY_ROW}:$H${COMMENTARY_ROW + COMMENTARY_SLOTS - 1}"
    for index, (formula, note) in enumerate(zip(_commentary_formulas(ctx), notes)):
        w.formula(f"H{COMMENTARY_ROW + index}", formula, note, styles("plain", text_wrap=True))
    for index in range(COMMENTARY_SLOTS):
        r = COMMENTARY_ROW + index
        nth = (
            f"AGGREGATE(15,6,(ROW({helper})-ROW($H${COMMENTARY_ROW})+1)/({helper}<>\"\"),{index + 1})"
        )
        expected = f"• {shown[index]}" if index < len(shown) else ""
        w.merge_formula(f"B{r}:F{r}", f'IFERROR("• "&INDEX({helper},{nth}),"")', expected,
                        styles("plain", text_wrap=True, valign="top"))
        w.ws.set_row(r - 1, 28)

    issues_row = COMMENTARY_ROW + COMMENTARY_SLOTS + 1
    w.section(f"B{issues_row}:F{issues_row}", "Validation issues")
    checks = range(L.CHECKS_FIRST_ROW, L.CHECKS_FIRST_ROW + len(report.checks))
    status = lambda column, r: x.ref(L.RISK_INPUT, f"${column}${r}")  # noqa: E731
    listing = "&".join(
        f'IF({status("G", r)}="FAIL",CHAR(10)&"• "&{status("F", r)}&" – "&{status("H", r)},"")' for r in checks
    )
    expected = NO_ISSUES if report.is_valid else "\n".join(f"• {c.location} – {c.message}" for c in report.errors)
    w.merge_formula(
        f"B{issues_row + 1}:F{issues_row + 1}",
        f'IF(COUNTIF({L.VALIDATION_CHECKS},"FAIL")=0,"{NO_ISSUES}",MID({listing},2,32767))',
        expected,
        styles("plain", text_wrap=True, valign="top"),
    )
    w.ws.set_row(issues_row, 66)
    w.red_when(f"B{issues_row + 1}", f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")>0')

    footer = issues_row + 3
    w.merge(
        f"B{footer}:F{footer}",
        "Synthetic rates and claims - demonstration only; not an actuarially approved pricing tool. "
        "Every pricing value on this quotation links directly to the Pricing Engine.",
        styles("note"),
    )
    w.ws.set_row(footer - 1, 28)


def _weight(credibility: float, claims: float | None) -> str:
    return f"{pct(credibility)} × {gbp(claims)}"
