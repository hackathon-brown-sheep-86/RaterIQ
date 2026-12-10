"""Shared layout for the key/value calculation sheets (Experience, Book Rating, Pricing Engine).

Columns: A item, B value (the live formula), C driver, D the formula in column B as text.
"""

from __future__ import annotations

from dataclasses import dataclass

from rateriq.excel.styles import MUTED
from rateriq.excel.writer import SheetWriter


@dataclass(frozen=True, slots=True)
class CalcRow:
    row: int
    label: str
    formula: str = ""
    expected: object = None
    kind: str = "text"
    driver: str = ""  # formula for column C
    driver_expected: object = ""
    style: str = "calc"  # calc | result | section | status


def section(row: int, title: str) -> CalcRow:
    return CalcRow(row, title, style="section")


def render(w: SheetWriter, rows: list[CalcRow]) -> None:
    styles = w.styles
    w.title_block("D")
    w.ws.set_column("A:A", 44)
    w.ws.set_column("B:B", 18)
    w.ws.set_column("C:C", 42)
    w.ws.set_column("D:D", 96)
    w.ws.set_default_row(17)
    for column, header in zip("ABCD", ("Item", "Value", "Driver", "Excel formula in column B")):
        w.value(f"{column}3", header, styles("header"))
    w.ws.freeze_panes(3, 0)

    for row in rows:
        r = row.row
        if row.style == "section":
            w.section(f"A{r}:D{r}", row.label)
            continue
        strong = row.style in ("result", "status")
        w.value(f"A{r}", row.label, styles("label", bold=strong))
        align = "center" if row.style == "status" else None
        value_format = styles("calc", row.kind, bold=strong, **({"align": align} if align else {}))
        w.formula(f"B{r}", row.formula, row.expected, value_format)
        if row.driver:
            w.formula(f"C{r}", row.driver, row.driver_expected, styles("label", font_color=MUTED))
        else:
            w.value(f"C{r}", None, styles("label"))
        w.text(f"D{r}", "=" + row.formula, styles("formula", border=1, border_color="#D5DBE5"))
        w.red_when(f"B{r}", f"ISERROR(B{r})")
