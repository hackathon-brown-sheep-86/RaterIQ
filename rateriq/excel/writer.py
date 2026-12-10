"""Worksheet writer that pairs every formula with the value the Python rater calculates for it.

Each formula is written with that value as its cached result, so the workbook shows correct
figures even in viewers that never recalculate, and is recorded in a ledger that
:mod:`rateriq.excel.verify` checks against a real recalculation of the workbook.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time

from xlsxwriter.format import Format
from xlsxwriter.worksheet import Worksheet

from rateriq.excel.styles import TAB_COLOURS, Styles
from rateriq.web.sheets import KIND_LABELS, SHEETS, Sheet

EXCEL_EPOCH = date(1899, 12, 30)


@dataclass(frozen=True, slots=True)
class FormulaCell:
    """A formula cell and the value the Python rater calculates for it (None = Excel error)."""

    sheet: str
    cell: str
    formula: str
    expected: object


def cached_value(expected: object) -> object:
    if expected is None:
        return "#N/A"
    if isinstance(expected, bool):
        return expected
    if isinstance(expected, datetime):
        return (expected - datetime.combine(EXCEL_EPOCH, time())).total_seconds() / 86400
    if isinstance(expected, date):
        return float((expected - EXCEL_EPOCH).days)
    if isinstance(expected, (int, float)):
        return float(expected) if math.isfinite(expected) else "#NUM!"
    return str(expected)


class SheetWriter:
    """Writes values and formulas to one worksheet and records each formula in the ledger."""

    def __init__(self, worksheet: Worksheet, sheet: Sheet, styles: Styles, ledger: list[FormulaCell]) -> None:
        self.ws = worksheet
        self.sheet = sheet
        self.name = sheet.title
        self.styles = styles
        self.ledger = ledger

    def formula(self, cell: str, formula: str, expected: object, fmt: Format | None = None) -> None:
        text = "=" + formula
        self.ws.write_formula(cell, text, fmt, cached_value(expected))
        self.ledger.append(FormulaCell(self.name, cell, text, expected))

    def value(self, cell: str, value: object, fmt: Format | None = None) -> None:
        if value is None or value == "":
            self.ws.write_blank(cell, None, fmt)
        elif isinstance(value, bool):
            self.ws.write_boolean(cell, value, fmt)
        elif isinstance(value, (int, float)):
            self.ws.write_number(cell, value, fmt)
        elif isinstance(value, datetime):
            self.ws.write_datetime(cell, value, fmt)
        elif isinstance(value, date):
            self.ws.write_datetime(cell, datetime.combine(value, time()), fmt)
        else:
            self.ws.write_string(cell, str(value), fmt)

    def text(self, cell: str, text: str, fmt: Format | None = None) -> None:
        """Write literal text - even text that starts with "=" (formula legends) stays text."""
        self.ws.write_string(cell, text, fmt)

    def merge(self, cells: str, value: object, fmt: Format) -> None:
        self.ws.merge_range(cells, "", fmt)
        self.value(cells.split(":")[0], value, fmt)

    def merge_formula(self, cells: str, formula: str, expected: object, fmt: Format) -> None:
        self.ws.merge_range(cells, "", fmt)
        self.formula(cells.split(":")[0], formula, expected, fmt)

    def title_block(self, last_column: str) -> None:
        """Rows 1-2: dark navy worksheet title and a subtitle describing the sheet."""
        sheet = self.sheet
        self.ws.set_row(0, 30)
        self.ws.set_row(1, 20)
        self.merge(f"A1:{last_column}1", sheet.title, self.styles("title"))
        subtitle = f"Worksheet {sheet.number} of {len(SHEETS)} · {KIND_LABELS[sheet.kind]} — {sheet.summary}"
        self.merge(f"A2:{last_column}2", subtitle, self.styles("subtitle"))
        self.ws.set_tab_color(TAB_COLOURS[sheet.kind])
        self.ws.hide_gridlines(2)
        self.ws.set_landscape()
        self.ws.set_paper(9)  # A4
        self.ws.fit_to_pages(1, 0)
        self.ws.set_margins(left=0.4, right=0.4, top=0.5, bottom=0.5)
        self.ws.set_footer(f"&L&8{sheet.title}&R&8Page &P of &N")

    def section(self, cells: str, title: str) -> None:
        if ":" in cells:
            self.merge(cells, title.upper(), self.styles("section"))
        else:
            self.value(cells, title.upper(), self.styles("section"))

    def red_when(self, cells: str, condition: str) -> None:
        """Conditional format: red validation-error fill when ``condition`` (a formula) is true."""
        self.ws.conditional_format(cells, {"type": "formula", "criteria": "=" + condition, "format": self.error_format})

    def status_colours(self, cells: str, good: str, bad: str) -> None:
        for value, fmt in ((good, self.ok_format), (bad, self.error_format)):
            self.ws.conditional_format(
                cells, {"type": "cell", "criteria": "equal to", "value": f'"{value}"', "format": fmt}
            )

    @property
    def error_format(self) -> Format:
        return self.styles.conditional("error")

    @property
    def ok_format(self) -> Format:
        return self.styles.conditional("ok")
