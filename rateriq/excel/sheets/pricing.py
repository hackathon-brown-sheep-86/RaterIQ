"""15. Pricing Engine (Section 15): credibility blend, loadings, final premium and quote status."""

from __future__ import annotations

from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.sheets._calc import CalcRow, render, section
from rateriq.web.sheets import Sheet

INVALID_ALERT = "⚠ The final quoted premium is not valid until every validation check passes."


def build(ctx: BuildContext, sheet: Sheet) -> None:
    p, report = ctx.result.pricing, ctx.result.validation
    status_driver = (
        "All validation checks passed" if report.is_valid else f"{report.error_count} validation check(s) failed"
    )
    rows = [
        section(4, "Expected Claims"),
        CalcRow(5, "Book Expected Claims", "'Book Rating'!B14", p.book_expected_claims, "gbp2"),
        CalcRow(6, "Experience Expected Claims", "'Experience Rating'!B11", p.experience_expected_claims, "gbp2"),
        section(7, "Credibility Weighting"),
        CalcRow(8, "Book Credibility", L.risk("book_credibility"), p.book_credibility, "pct"),
        CalcRow(9, "Experience Credibility", L.risk("experience_credibility"), p.experience_credibility, "pct"),
        section(10, "Blended Claims"),
        CalcRow(11, "Blended Expected Claims", "B5*B8+B6*B9", p.blended_expected_claims, "gbp2", style="result"),
        section(12, "Loadings"),
        CalcRow(13, "Expense Ratio", L.risk("expense_ratio"), p.expense_ratio, "pct"),
        CalcRow(14, "Profit Ratio", L.risk("target_profit_ratio"), p.profit_ratio, "pct"),
        section(15, "Technical Premium"),
        CalcRow(
            16, "Technical Premium", "IF(ROUND(B13+B14,9)<1,IFERROR(B11/(1-B13-B14),0),0)", p.technical_premium, "gbp2",
            style="result",
        ),
        section(17, "Underwriter Adjustment"),
        CalcRow(18, "Underwriter Adjustment", L.risk("underwriter_adjustment"), p.underwriter_adjustment, "signed_pct"),
        section(19, "Final Premium"),
        CalcRow(20, "Final Quoted Premium", "B16*(1+B18)", p.final_quoted_premium, "gbp2", style="result"),
        section(21, "Key Ratios"),
        CalcRow(22, "Expected Loss Ratio", "IFERROR(B11/B20,0)", p.expected_loss_ratio, "pct"),
        CalcRow(23, "Premium Rate (per £1,000 turnover)", "IFERROR(B20/'Risk Input'!B15*1000,0)", p.premium_rate, "rate"),
        section(24, "Quote Status"),
        CalcRow(
            25, "Quote Status", f'IF(COUNTIF({L.VALIDATION_CHECKS},"FAIL")=0,"VALID","INVALID")', p.quote_status,
            style="status",
            driver=(
                f'IF(B25="VALID","All validation checks passed",'
                f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")&" validation check(s) failed")'
            ),
            driver_expected=status_driver,
        ),
    ]
    w = ctx.add_sheet(sheet)
    render(w, rows)
    w.status_colours("B25", "VALID", "INVALID")
    w.red_when("B20", '$B$25="INVALID"')
    w.merge_formula(
        "A27:D27",
        f'IF(B25="VALID","","{INVALID_ALERT}")',
        "" if p.quote_valid else INVALID_ALERT,
        w.styles("plain", bold=True, font_color="#9C0006"),
    )
