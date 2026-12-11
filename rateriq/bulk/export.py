"""Bulk downloads: the CSV template, the results CSV and the results Excel workbook."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence

import xlsxwriter

from rateriq.bulk.batch import Batch
from rateriq.bulk.columns import OUTPUT_COLUMNS, RISK_FIELDS, input_cells, input_columns
from rateriq.bulk.rating import PolicyRow, Portfolio
from rateriq.config import BULK_TEMPLATE_CLAIM_YEARS, WORKBOOK_TITLE
from rateriq.excel.styles import FONT, FONT_SIZE, NAVY, Styles
from rateriq.models import WorkbookInputs
from rateriq.web.forms import TEXT_KINDS

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_TEXT_POSITIONS = frozenset(i for i, spec in enumerate(RISK_FIELDS) if spec.kind in TEXT_KINDS)
TABLE = "tblBulkResults"


def safe_text(text: str) -> str:
    """Stop spreadsheet apps treating user-supplied text as a formula (CSV injection)."""
    return "'" + text if text.startswith(_FORMULA_START) else text


def download_name(filename: str, suffix: str) -> str:
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", filename)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")[:60] or "bulk"
    return f"{stem}{suffix}"


def _csv(rows: Sequence[Sequence[object]]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\r\n").writerows(rows)
    return buffer.getvalue()


def _safe_inputs(inputs: WorkbookInputs, claim_years: int, *, percent_signs: bool) -> list[str]:
    cells = input_cells(inputs, claim_years, percent_signs=percent_signs)
    return [safe_text(cell) if position in _TEXT_POSITIONS else cell for position, cell in enumerate(cells)]


def template_csv() -> str:
    """Header row plus the specification's demo policy as a worked example."""
    years = BULK_TEMPLATE_CLAIM_YEARS
    return _csv([input_columns(years), _safe_inputs(WorkbookInputs(), years, percent_signs=True)])


def policies_csv(policies: Sequence[WorkbookInputs]) -> str:
    """Policies in the upload layout (used for the sample file)."""
    years = max([BULK_TEMPLATE_CLAIM_YEARS, *(len(p.claims_history) for p in policies)])
    return _csv([input_columns(years), *(_safe_inputs(p, years, percent_signs=True) for p in policies)])


def _number(value: float | None, decimals: int) -> str:
    if value is None:
        return "#N/A"
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def results_csv(rows: Sequence[PolicyRow]) -> str:
    """Every policy with its (possibly edited) inputs and every output. Can be uploaded again."""
    years = max([BULK_TEMPLATE_CLAIM_YEARS, *(len(row.policy.inputs.claims_history) for row in rows)])
    lines: list[list[str]] = [["row", *input_columns(years), *OUTPUT_COLUMNS]]
    for row in rows:
        r = row.result
        book, experience, pricing = r.book, r.experience, r.pricing
        outputs = [
            _number(book.trade_base_rate, 6),
            _number(book.territory_factor, 6),
            _number(book.limit_factor, 6),
            _number(book.deductible_factor, 6),
            _number(book.risk_management_factor, 6),
            _number(book.adjusted_book_rate, 6),
            _number(book.expected_claims, 2),
            _number(experience.historical_incurred, 2),
            _number(experience.adjusted_ultimate_claims, 2),
            _number(experience.experience_loss_rate, 6),
            _number(experience.expected_claims, 2),
            _number(pricing.blended_expected_claims, 2),
            _number(pricing.technical_premium, 2),
            _number(pricing.final_quoted_premium, 2),
            _number(pricing.expected_loss_ratio, 6),
            _number(pricing.premium_rate, 6),
            pricing.quote_status,
            str(r.validation.error_count),
            safe_text("; ".join(row.messages)),
            "yes" if row.policy.edited else "no",
        ]
        lines.append([str(row.policy.row), *_safe_inputs(row.policy.inputs, years, percent_signs=False), *outputs])
    return _csv(lines)


# --------------------------------------------------------------------------- Excel

RESULT_COLUMNS: tuple[tuple[str, str | None, int, bool], ...] = (
    # header, number format, width, total
    ("Row", "integer", 6, False),
    ("Policy Reference", None, 16, False),
    ("Customer Name", None, 30, False),
    ("Trade Code", None, 10, False),
    ("Industry", None, 22, False),
    ("Coverage Territory", None, 18, False),
    ("Annual Turnover", "gbp", 15, True),
    ("Limit of Indemnity", "gbp", 15, False),
    ("Deductible", "gbp", 12, False),
    ("Risk Quality", None, 13, False),
    ("Experience Credibility", "pct", 12, False),
    ("Book Expected Claims", "gbp2", 15, True),
    ("Experience Expected Claims", "gbp2", 15, True),
    ("Blended Expected Claims", "gbp2", 15, True),
    ("Technical Premium", "gbp2", 15, True),
    ("Underwriter Adjustment", "signed_pct", 13, False),
    ("Final Quoted Premium", "gbp2", 16, True),
    ("Expected Loss Ratio", "pct", 12, False),
    ("Premium Rate", "rate", 11, False),
    ("Quote Status", None, 11, False),
    ("Failed Checks", "integer", 9, True),
    ("Validation Messages", None, 70, False),
    ("Edited", None, 8, False),
)


def _result_values(row: PolicyRow) -> list[object]:
    risk, pricing = row.risk, row.result.pricing
    text = lambda value: safe_text(value) if value else None  # noqa: E731
    return [
        row.policy.row,
        text(risk.policy_reference),
        text(risk.customer_name),
        text(risk.trade_code),
        row.trade.description if row.trade else None,
        text(risk.coverage_territory),
        risk.annual_turnover,
        risk.limit_of_indemnity,
        risk.deductible,
        text(risk.risk_quality),
        risk.experience_credibility,
        pricing.book_expected_claims,
        pricing.experience_expected_claims,
        pricing.blended_expected_claims,
        pricing.technical_premium,
        pricing.underwriter_adjustment,
        pricing.final_quoted_premium,
        pricing.expected_loss_ratio,
        pricing.premium_rate,
        pricing.quote_status,
        row.result.validation.error_count,
        text("; ".join(row.messages)),
        "Yes" if row.policy.edited else None,
    ]


def _col(header: str) -> str:
    return f"{TABLE}[{header}]"


def _results_sheet(workbook, styles: Styles, batch: Batch, rows: Sequence[PolicyRow], portfolio: Portfolio) -> None:
    ws = workbook.add_worksheet("Bulk Results")
    last = len(RESULT_COLUMNS) - 1
    ws.set_row(0, 28)
    ws.merge_range(0, 0, 0, last, "Bulk Rating Results", styles("title"))
    summary = (
        f"{batch.filename} · uploaded {batch.uploaded_at:%d/%m/%Y %H:%M} UTC · {portfolio.policies} policies · "
        f"{portfolio.valid} valid · {portfolio.invalid} invalid · {portfolio.not_rated} rows not rated · "
        "filter Quote Status to VALID to total the premium that can be offered"
    )
    ws.merge_range(1, 0, 1, last, safe_text(summary), styles("subtitle"))
    for index, (_header, _kind, width, _total) in enumerate(RESULT_COLUMNS):
        ws.set_column(index, index, width)
    if not rows:
        ws.write(3, 0, "No policies were rated - see the Not Rated sheet.", styles("note"))
        return
    ws.set_row(3, 32)
    data = [_result_values(row) for row in rows]
    columns = []
    for index, (header, kind, _width, total) in enumerate(RESULT_COLUMNS):
        column: dict[str, object] = {
            "header": header,
            "header_format": styles("header"),
            "format": styles("plain", kind, text_wrap=header == "Validation Messages"),
        }
        if header == "Row":
            column["total_string"] = "Total"
        elif total:
            # A fully qualified reference (not the short [Column] form) so every spreadsheet app can evaluate it;
            # SUBTOTAL(109, ...) totals only the rows left visible by the table's filters.
            column["total_function"] = f"=SUBTOTAL(109,{_col(header)})"
            column["total_value"] = sum(values[index] or 0 for values in data)
        columns.append(column)
    first, end = 4, 4 + len(rows) - 1  # zero-based rows of the first and last policy
    ws.add_table(
        3,
        0,
        end + 1,
        last,
        {"name": TABLE, "style": "Table Style Light 9", "total_row": True, "columns": columns, "data": data},
    )
    status = next(i for i, column in enumerate(RESULT_COLUMNS) if column[0] == "Quote Status")
    for value, name in (("VALID", "ok"), ("INVALID", "error")):
        ws.conditional_format(first, status, end, status,
                              {"type": "cell", "criteria": "equal to", "value": f'"{value}"', "format": styles.conditional(name)})
    ws.freeze_panes(4, 3)


def _portfolio_sheet(workbook, styles: Styles, portfolio: Portfolio) -> None:
    ws = workbook.add_worksheet("Portfolio")
    ws.set_column("A:A", 38)
    ws.set_column("B:B", 20)
    ws.set_column("C:C", 14)
    ws.set_column("D:D", 20)
    ws.set_column("E:E", 12)
    ws.set_row(0, 28)
    ws.merge_range("A1:E1", "Portfolio Summary", styles("title"))
    ws.merge_range("A2:E2", safe_text(f"{portfolio.filename} · totals and ratios cover VALID quotes only"), styles("subtitle"))

    valid, status = '"VALID"', _col("Quote Status")
    live = portfolio.policies > 0  # with no rated policies there is no results table to refer to

    def sumifs(header: str) -> str:
        return f"=SUMIFS({_col(header)},{status},{valid})"

    # key, label, formula (None = value only), Python value, number format
    kpis: list[tuple[str, str, str | None, float, str]] = [
        ("policies", "Policies rated", f"=ROWS({_col('Policy Reference')})", portfolio.policies, "integer"),
        ("valid", "Valid quotes", f"=COUNTIF({status},{valid})", portfolio.valid, "integer"),
        ("invalid", "Invalid quotes", f'=COUNTIF({status},"INVALID")', portfolio.invalid, "integer"),
        ("not_rated", "Rows not rated (unreadable values)", None, portfolio.not_rated, "integer"),
        ("edited", "Policies edited in RaterIQ", f'=COUNTIF({_col("Edited")},"Yes")', portfolio.edited, "integer"),
        ("turnover", "Annual turnover", sumifs("Annual Turnover"), portfolio.turnover, "gbp"),
        ("book", "Book expected claims", sumifs("Book Expected Claims"), portfolio.book_expected_claims, "gbp"),
        ("experience", "Experience expected claims", sumifs("Experience Expected Claims"),
         portfolio.experience_expected_claims, "gbp"),
        ("blended", "Blended expected claims", sumifs("Blended Expected Claims"), portfolio.blended_expected_claims, "gbp"),
        ("technical", "Technical premium", sumifs("Technical Premium"), portfolio.technical_premium, "gbp2"),
        ("final", "Final quoted premium", sumifs("Final Quoted Premium"), portfolio.final_quoted_premium, "gbp2"),
    ]
    cell = {key: f"B{4 + offset}" for offset, (key, *_rest) in enumerate(kpis)}
    kpis += [
        ("loss_ratio", "Expected loss ratio", f"=IFERROR({cell['blended']}/{cell['final']},0)",
         portfolio.expected_loss_ratio, "pct"),
        ("premium_rate", "Premium rate per £1,000 turnover", f"=IFERROR({cell['final']}/{cell['turnover']}*1000,0)",
         portfolio.premium_rate, "rate"),
        ("average", "Average premium per valid quote", f"=IFERROR({cell['final']}/{cell['valid']},0)",
         portfolio.average_premium, "gbp2"),
    ]
    ws.merge_range("A3:B3", "KEY FIGURES", styles("section"))
    for offset, (key, label, formula, expected, kind) in enumerate(kpis):
        row = 3 + offset  # zero-based; the first KPI is in Excel row 4
        strong = key == "final"
        ws.write(row, 0, label, styles("label", bold=strong))
        if formula is None or not live:
            ws.write_number(row, 1, expected, styles("calc", kind, bold=strong))
        else:
            ws.write_formula(row, 1, formula, styles("calc", kind, bold=strong), expected)

    top = 3 + len(kpis) + 1
    ws.merge_range(top, 0, top, 4, "PREMIUM BY TRADE (VALID QUOTES)", styles("section"))
    for col, header in enumerate(("Trade Code", "Industry", "Valid quotes", "Final quoted premium", "Share")):
        ws.write(top + 1, col, header, styles("header"))
    total_cell = cell["final"].replace("B", "$B$")
    for offset, trade in enumerate(portfolio.trades):
        row = top + 2 + offset
        code = f"$A{row + 1}"
        ws.write(row, 0, trade.code, styles("label"))
        ws.write(row, 1, trade.industry, styles("label"))
        ws.write_formula(row, 2, f"=COUNTIFS({_col('Trade Code')},{code},{status},{valid})", styles("calc", "integer"), trade.policies)
        ws.write_formula(row, 3, f"=SUMIFS({_col('Final Quoted Premium')},{_col('Trade Code')},{code},{status},{valid})",
                         styles("calc", "gbp"), trade.final_quoted_premium)
        share = trade.final_quoted_premium / portfolio.final_quoted_premium if portfolio.final_quoted_premium else 0.0
        ws.write_formula(row, 4, f"=IFERROR(D{row + 1}/{total_cell},0)", styles("calc", "pct"), share)
    if portfolio.trades:
        chart = workbook.add_chart({"type": "bar"})
        first, last = top + 3, top + 2 + len(portfolio.trades)
        chart.add_series({
            "name": "Final quoted premium",
            "categories": f"=Portfolio!$B${first}:$B${last}",
            "values": f"=Portfolio!$D${first}:$D${last}",
            "fill": {"color": NAVY},
            "data_labels": {"value": True, "num_format": '"£"#,##0'},
        })
        chart.set_title({"name": "Final quoted premium by trade", "name_font": {"name": FONT, "size": 11, "color": NAVY}})
        chart.set_legend({"none": True})
        chart.set_y_axis({"reverse": True})
        chart.set_x_axis({"num_format": '"£"#,##0', "min": 0})
        chart.set_size({"width": 620, "height": max(260, 40 + 28 * len(portfolio.trades))})
        ws.insert_chart("G4", chart)

    top = top + 3 + len(portfolio.trades)
    if portfolio.scenarios:
        ws.merge_range(top, 0, top, 4, "SCENARIOS - EACH VALID QUOTE RE-RATED, PREMIUMS TOTALLED", styles("section"))
        for col, header in enumerate(("Scenario", "Total quoted premium", "Difference", "% difference")):
            ws.write(top + 1, col, header, styles("header"))
        for offset, scenario in enumerate(portfolio.scenarios):
            row = top + 2 + offset
            ws.write(row, 0, scenario.name, styles("label"))
            ws.write_number(row, 1, scenario.quoted_premium, styles("calc", "gbp2"))
            ws.write_number(row, 2, scenario.difference, styles("calc", "signed_gbp"))
            ws.write_number(row, 3, scenario.percentage, styles("calc", "signed_pct"))
        top += 3 + len(portfolio.scenarios)
    if portfolio.failures:
        ws.merge_range(top, 0, top, 4, "VALIDATION ISSUES", styles("section"))
        for col, header in enumerate(("Validation check", "Policies failing")):
            ws.write(top + 1, col, header, styles("header"))
        for offset, (check, count) in enumerate(portfolio.failures):
            ws.write(top + 2 + offset, 0, check, styles("label"))
            ws.write_number(top + 2 + offset, 1, count, styles("calc", "integer"))


def _not_rated_sheet(workbook, styles: Styles, batch: Batch) -> None:
    ws = workbook.add_worksheet("Not Rated")
    ws.set_column("A:A", 8)
    ws.set_column("B:B", 22)
    ws.set_column("C:C", 110)
    ws.merge_range("A1:C1", "Rows Not Rated", styles("title"))
    ws.merge_range("A2:C2", "These rows had unreadable values; fix them in the CSV and upload again.", styles("subtitle"))
    for col, header in enumerate(("Row", "Reference", "Problems")):
        ws.write(3, col, header, styles("header"))
    for offset, error in enumerate(batch.rejected):
        ws.write_number(4 + offset, 0, error.row, styles("label"))
        ws.write(4 + offset, 1, safe_text(error.reference), styles("label"))
        ws.write(4 + offset, 2, safe_text(" ".join(error.messages)), styles("label", text_wrap=True))


def results_workbook(batch: Batch, rows: Sequence[PolicyRow], portfolio: Portfolio) -> bytes:
    """An .xlsx report: per-policy results table, portfolio summary and rows not rated."""
    buffer = io.BytesIO()
    # Uploaded text is never turned into a formula or link: real formulas are written with write_formula.
    workbook = xlsxwriter.Workbook(
        buffer,
        {
            "in_memory": True,
            "strings_to_formulas": False,
            "strings_to_urls": False,
            "default_format_properties": {"font_name": FONT, "font_size": FONT_SIZE},
        },
    )
    styles = Styles(workbook)
    _results_sheet(workbook, styles, batch, rows, portfolio)
    _portfolio_sheet(workbook, styles, portfolio)
    if batch.rejected:
        _not_rated_sheet(workbook, styles, batch)
    workbook.set_properties({"title": f"{WORKBOOK_TITLE} - bulk results", "subject": batch.filename})
    workbook.close()
    return buffer.getvalue()
