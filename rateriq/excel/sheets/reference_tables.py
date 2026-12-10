"""Sheets 4-8, 10 and 11: the rating tables (grey) and assumption tables (yellow) as named Excel tables."""

from __future__ import annotations

from xlsxwriter.utility import xl_col_to_name

from rateriq.config import ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY
from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.models import normalise_key
from rateriq.web.presenters import active_reference_keys
from rateriq.web.sheets import Sheet

APPLIED = "◄ Applied"
KEY_FIRST_ROW = 5


def in_use_condition(ctx: BuildContext, table_name: str, key: str) -> str:
    """True when the table row whose key is in ``key`` is used by the current quote."""
    text_inputs = {"trade_rates": "trade_code", "territory_factors": "coverage_territory", "risk_factors": "risk_quality"}
    number_inputs = {"limit_factors": "limit_of_indemnity", "deductible_factors": "deductible"}
    if table_name in text_inputs:
        return f"TRIM({key})=TRIM({L.risk(text_inputs[table_name], absolute=True)})"
    if table_name in number_inputs:
        cell = L.risk(number_inputs[table_name], absolute=True)
        return f"AND(ISNUMBER({cell}),{key}={cell})"
    if table_name == "inflation_rates":
        keys = (ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY)
        return "OR(" + ",".join(f"TRIM({key})={x.literal(k)}" for k in keys) + ")"
    if table_name == "development_factors":
        return f"COUNTIF({L.claims_range(L.CLAIMS_ADJUSTMENT, 'K', ctx.claims_count)},{key})>0"
    raise KeyError(table_name)


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    styles = w.styles
    table = ctx.reference.table(sheet.table or "")
    columns = table.columns
    role = "assume" if sheet.kind == "assumption" else "ref"
    kinds = {"key": None if sheet.key_format == "text" else sheet.key_format, "value": sheet.value_format, "description": None}
    in_use_column = xl_col_to_name(len(columns))
    last_row = KEY_FIRST_ROW + len(table.rows) - 1

    band = xl_col_to_name(max(len(columns), 6))  # keep the title band readable on narrow tables
    w.title_block(band)
    widths = {"key": 26, "description": 34, "value": 24}
    for index, (field, _label) in enumerate(columns):
        w.ws.set_column(index, index, widths[field])
    w.ws.set_column(len(columns), len(columns), 13)
    w.ws.set_row(2, 32)
    w.merge(f"A3:{band}3", f"Excel table {table.name}. {sheet.usage}", styles("note"))
    w.ws.set_row(3, 30)

    w.ws.add_table(
        3,
        0,
        last_row - 1,
        len(columns) - 1,
        {
            "name": table.name,
            "style": None,
            "autofilter": True,
            "columns": [
                {"header": label, "format": styles(role, kinds[field]), "header_format": styles("header")}
                for field, label in columns
            ],
            "data": [[getattr(row, field) for field, _label in columns] for row in table.rows],
        },
    )

    active = active_reference_keys(ctx.result, sheet.table or "")
    w.value(f"{in_use_column}4", "In Use", styles("header", align="center"))
    for offset, row in enumerate(table.rows):
        r = KEY_FIRST_ROW + offset
        expected = APPLIED if normalise_key(row.key) in active else ""
        condition = in_use_condition(ctx, sheet.table or "", f"$A{r}")
        w.formula(f"{in_use_column}{r}", f'IF({condition},"{APPLIED}","")', expected, styles("label", align="center"))
    applied = styles.conditional("applied")
    w.ws.conditional_format(
        f"A{KEY_FIRST_ROW}:{in_use_column}{last_row}",
        {"type": "formula", "criteria": f'=${in_use_column}{KEY_FIRST_ROW}<>""', "format": applied},
    )
    w.ws.freeze_panes(4, 0)
    w.merge(
        f"A{last_row + 2}:{band}{last_row + 2}",
        "Lookups use exact matching. Rows marked ◄ Applied are used by the current quote. Edit or add rows inside "
        "the table and every lookup, dropdown and calculation updates automatically.",
        styles("note"),
    )
    w.ws.set_row(last_row + 1, 30)
