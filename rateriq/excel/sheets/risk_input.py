"""3. Risk Input (Section 3): inputs in column B, live pricing and the 24 validation checks.

Every validation check mirrors :mod:`rateriq.engine.validation` - same order, same condition and
the same failure message - and the final quote is VALID only when all of them pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from rateriq.config import (
    CLAIMS_LOOKBACK_YEARS,
    MONEY_TOLERANCE,
    SUPPORTED_PRODUCTS,
    TRANSACTION_TYPES,
    UNDERWRITER_ADJUSTMENT_MAX,
    UNDERWRITER_ADJUSTMENT_MIN,
)
from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext
from rateriq.excel.styles import MUTED
from rateriq.excel.writer import SheetWriter
from rateriq.models import RatingTable
from rateriq.models.inputs import MAX_AMOUNT, MAX_COUNT, MAX_RATIO, MAX_YEAR, MIN_YEAR
from rateriq.web.forms import RISK_INPUT_SECTIONS, FieldSpec
from rateriq.web.presenters import risk_input_notes
from rateriq.web.sheets import Sheet

INPUT_FORMATS = {"money": "gbp", "money_choice": "gbp", "integer": "integer", "percent": "pct", "year": "year", "date": "date"}
LOOKED_UP_NOTES = ("trade_code", "limit_of_indemnity", "deductible", "coverage_territory", "risk_quality")
CHECK_INPUTS = {  # validation check -> Risk Input fields highlighted red when it fails
    "customer_name": ("customer_name",),
    "policy_reference": ("policy_reference",),
    "trade_code": ("trade_code",),
    "territory": ("territory",),
    "transaction_type": ("transaction_type",),
    "policy_period": ("policy_start_date", "policy_end_date"),
    "annual_turnover": ("annual_turnover",),
    "exposure": ("number_of_employees", "annual_payroll", "number_of_locations"),
    "product": ("product",),
    "limit_of_indemnity": ("limit_of_indemnity",),
    "deductible": ("deductible",),
    "coverage_territory": ("coverage_territory",),
    "risk_quality": ("risk_quality",),
    "experience_credibility": ("experience_credibility",),
    "loadings": ("expense_ratio", "target_profit_ratio"),
    "underwriter_adjustment": ("underwriter_adjustment",),
    "rating_year": ("rating_year",),
    "rating_year_alignment": ("policy_start_date", "rating_year"),
}
PARAMETERS_ROW = 39


@dataclass(frozen=True, slots=True)
class CheckFormula:
    condition: str
    message: str  # failure message (formula)
    description: str | None = None  # formula, when the description depends on an editable parameter


def cell(field: str) -> str:
    return f"B{L.RISK_ROWS[field]}"


def check_formulas(ctx: BuildContext) -> dict[str, CheckFormula]:
    ref, n = ctx.reference, ctx.claims_count
    claims_rows = range(L.CLAIMS_FIRST_ROW, L.claims_last_row(n) + 1)
    years = L.claims_range(L.CLAIMS_HISTORY, "A", n)
    start, end, rating_year = cell("policy_start_date"), cell("policy_end_date"), cell("rating_year")

    def history(column: str, row: int) -> str:
        return x.ref(L.CLAIMS_HISTORY, f"${column}${row}")

    def year_text(row: int, blank: str = "(blank year)") -> str:
        return f'IF(ISBLANK({history("A", row)}),{x.literal(blank)},{history("A", row)}&"")'

    def failing_years(condition, blank: str = "(blank year)") -> str:
        return x.join((condition(row), year_text(row, blank)) for row in claims_rows)

    def lookup(field: str, label: str, table: RatingTable, numeric: bool = False) -> CheckFormula:
        value, keys = cell(field), x.column(table.name, table.key_label)
        if numeric:
            condition = f"AND(NOT(ISBLANK({value})),ISNUMBER(MATCH({value},{keys},0)))"
            blank = f"ISBLANK({value})"
        else:
            condition = f"ISNUMBER(MATCH({x.exact_text(value)},{keys},0))"
            blank = f'TRIM({value}&"")=""'
        shown = f'IF({blank},"is blank","\'"&{x.display_text(value)}&"\' is not")'
        return CheckFormula(condition, f'{x.literal(label + " ")}&{shown}&{x.literal(f" in {table.name}.")}')

    band = f'{x.pct_text(L.UW_ADJ_MIN, 0)}&" to "&{x.pct_text(L.UW_ADJ_MAX, 0)}'
    adjustment, credibility = cell("underwriter_adjustment"), cell("experience_credibility")
    expense, profit, turnover = cell("expense_ratio"), cell("target_profit_ratio"), cell("annual_turnover")
    employees, payroll, locations = cell("number_of_employees"), cell("annual_payroll"), cell("number_of_locations")
    incurred, large = L.claims_range(L.CLAIMS_HISTORY, "E", n), L.claims_range(L.CLAIMS_HISTORY, "F", n)
    history_turnover = L.claims_range(L.CLAIMS_HISTORY, "G", n)
    ultimate = L.claims_range(L.CLAIMS_ADJUSTMENT, "M", n)
    amounts = x.ref(L.CLAIMS_HISTORY, f"$B${L.CLAIMS_FIRST_ROW}:$D${L.claims_last_row(n)}")
    stale = f"{rating_year}-{L.CLAIMS_LOOKBACK}"

    # Per-policy-year tests used to list the failing years in the claims messages.
    def is_stale(r: int) -> str:
        return f"AND(ISNUMBER({history('A', r)}),{history('A', r)}<{stale})"

    def has_negative(r: int) -> str:
        return f"MIN({x.ref(L.CLAIMS_HISTORY, f'$B${r}:$D${r}')},{history('F', r)})<0"

    def large_exceeds(r: int) -> str:
        return f"{history('F', r)}-{history('E', r)}>{L.MONEY_TOLERANCE}"

    def no_turnover(r: int) -> str:
        return f"NOT(N({history('G', r)})>0)"

    def not_developed(r: int) -> str:
        return f"NOT(ISNUMBER({x.ref(L.CLAIMS_ADJUSTMENT, f'$M${r}')}))"

    return {
        "customer_name": CheckFormula(f"LEN(TRIM({cell('customer_name')}))>0", x.literal("Customer name is blank.")),
        "policy_reference": CheckFormula(
            f"LEN(TRIM({cell('policy_reference')}))>0", x.literal("Policy reference is blank.")
        ),
        "trade_code": lookup("trade_code", "Trade code", ref.trade_rates),
        "territory": lookup("territory", "Territory", ref.territory_factors),
        "transaction_type": CheckFormula(
            f"ISNUMBER(MATCH({x.exact_text(cell('transaction_type'))},{L.TRANSACTION_TYPES_LIST},0))",
            x.literal(f"Business type (B10) must be one of: {', '.join(TRANSACTION_TYPES)}."),
        ),
        "policy_period": CheckFormula(
            f"AND(ISNUMBER({start}),ISNUMBER({end}),{end}>{start})",
            f'IF(AND(ISNUMBER({start}),ISNUMBER({end})),"Policy end date "&{x.date_text(end)}&'
            f'" must be after the start date "&{x.date_text(start)}&".","Policy start and end dates are both required.")',
        ),
        "annual_turnover": CheckFormula(
            f"AND(ISNUMBER({turnover}),{turnover}>0)", x.literal("Annual turnover must be greater than zero.")
        ),
        "exposure": CheckFormula(
            f"AND(ISNUMBER({employees}),{employees}>=0,ISNUMBER({payroll}),{payroll}>=0,N({locations})>=1)",
            x.literal("Employees and payroll must be zero or more and there must be at least one location."),
        ),
        "product": CheckFormula(
            f"ISNUMBER(MATCH({x.exact_text(cell('product'))},{L.PRODUCTS_LIST},0))",
            x.literal(f"Product must be: {', '.join(SUPPORTED_PRODUCTS)}."),
        ),
        "limit_of_indemnity": lookup("limit_of_indemnity", "Limit of indemnity", ref.limit_factors, numeric=True),
        "deductible": lookup("deductible", "Deductible", ref.deductible_factors, numeric=True),
        "coverage_territory": lookup("coverage_territory", "Coverage territory", ref.territory_factors),
        "risk_quality": lookup("risk_quality", "Risk quality", ref.risk_factors),
        "experience_credibility": CheckFormula(
            f"AND(ISNUMBER({credibility}),{credibility}>=0,{credibility}<=1)",
            x.literal("Experience credibility must be between 0% and 100%."),
        ),
        "loadings": CheckFormula(
            f"AND(ISNUMBER({expense}),ISNUMBER({profit}),N({expense})>=0,N({profit})>=0,ROUND(N({expense})+N({profit}),9)<1)",
            x.literal("Expense and target profit ratios must be zero or more and total less than 100%."),
        ),
        "underwriter_adjustment": CheckFormula(
            f"AND(OR(ISBLANK({adjustment}),ISNUMBER({adjustment})),"
            f"N({adjustment})>={L.UW_ADJ_MIN},N({adjustment})<={L.UW_ADJ_MAX})",
            f'"Underwriter adjustment "&{x.pct_text(f"N({adjustment})")}&" is outside the authority band of "&{band}&"."',
            description=f'"Underwriter adjustment within "&{band}',
        ),
        "rating_year": CheckFormula(
            f'AND(ISNUMBER({rating_year}),COUNTIF({years},">="&{rating_year})=0)',
            f'IF(ISNUMBER({rating_year}),"Rating year "&{rating_year}&" must be after every claims policy year.",'
            f'"Rating year is required.")',
        ),
        "rating_year_alignment": CheckFormula(
            f"AND(ISNUMBER({start}),ISNUMBER({rating_year}),YEAR({start})={rating_year})",
            f'IF(AND(ISNUMBER({start}),ISNUMBER({rating_year})),"Policy starts in "&YEAR({start})&'
            f'" but the rating year is "&{rating_year}&".","Policy start date and rating year are both required.")',
        ),
        "claims_years": CheckFormula(
            f"AND(COUNT({years})=ROWS({years}),SUMPRODUCT(--(COUNTIF({years},{years})>1))=0)",
            x.literal("Claims history needs at least one row, every row needs a policy year and years must not repeat."),
        ),
        "claims_window": CheckFormula(
            f'OR(NOT(ISNUMBER({rating_year})),COUNTIF({years},"<"&({stale}))=0)',
            f'"Policy year(s) "&{failing_years(is_stale)}&" are more than "&{L.CLAIMS_LOOKBACK}&'
            f'" years before rating year "&{rating_year}&"."',
            description=f'"Claims years are within "&{L.CLAIMS_LOOKBACK}&" years of the rating year"',
        ),
        "claims_amounts": CheckFormula(
            f'COUNTIF({amounts},"<0")+COUNTIF({large},"<0")=0',
            f'"Negative claim values in policy year(s): "&{failing_years(has_negative)}&"."',
        ),
        "large_claims": CheckFormula(
            f"SUMPRODUCT(--({large}-{incurred}>{L.MONEY_TOLERANCE}))=0",
            f'"Large claims exceed incurred claims in policy year(s): "&{failing_years(large_exceeds)}&"."',
        ),
        "historical_turnover": CheckFormula(
            f'COUNTIF({history_turnover},">0")=ROWS({history_turnover})',
            f'"Historical turnover must be greater than zero in policy year(s): "&{failing_years(no_turnover)}&"."',
        ),
        "claims_lookups": CheckFormula(
            f"COUNT({ultimate})=ROWS({ultimate})",
            f'"Inflation or development could not be applied to policy year(s): "&'
            f'{failing_years(not_developed, blank="None")}&"."',
        ),
    }


def _data_validation(spec: FieldSpec) -> dict[str, object] | None:
    if spec.kind in ("choice", "money_choice"):
        lists = {"transaction_types": L.TRANSACTION_TYPES_LIST, "products": L.PRODUCTS_LIST}
        source = lists.get(spec.options or "") or L.TABLE_LISTS[spec.options or ""]
        return {
            "validate": "list",
            "source": "=" + source,
            "input_title": spec.label[:32],
            "input_message": "Choose a value from the dropdown list.",
            "error_type": "warning",
            "error_title": "Value not in the list",
            "error_message": f"This {spec.label.lower()} is not in the rating tables. The quote will be marked "
            "INVALID until it is corrected.",
        }
    numeric = {
        "date": {"validate": "date", "minimum": date(MIN_YEAR, 1, 1), "maximum": date(MAX_YEAR, 12, 31)},
        "money": {"validate": "decimal", "minimum": -MAX_AMOUNT, "maximum": MAX_AMOUNT},
        "integer": {"validate": "integer", "minimum": -MAX_COUNT, "maximum": MAX_COUNT},
        "percent": {"validate": "decimal", "minimum": -MAX_RATIO, "maximum": MAX_RATIO},
        "year": {"validate": "integer", "minimum": MIN_YEAR, "maximum": MAX_YEAR},
    }.get(spec.kind)
    if numeric is None:
        return None
    hint = {"date": "Enter a date (dd/mm/yyyy).", "percent": "Enter a percentage, e.g. 22%."}.get(
        spec.kind, "Enter a number."
    )
    return {
        **numeric,
        "criteria": "between",
        "input_title": spec.label[:32],
        "input_message": hint,
        "error_title": "Invalid entry",
        "error_message": hint,
    }


def _inputs(ctx: BuildContext, w: SheetWriter) -> None:
    styles, risk = w.styles, ctx.inputs.risk_input
    notes = risk_input_notes(ctx.result, ctx.reference)
    note_formulas = _note_formulas(ctx)
    for heading, title in (("A", "Field"), ("B", "Value"), ("C", "Notes / looked-up values")):
        w.value(f"{heading}3", title, styles("header"))
    for section in RISK_INPUT_SECTIONS:
        w.section(f"A{section.row}:C{section.row}", section.title)
        for spec in section.fields:
            r = spec.row
            w.value(f"A{r}", spec.label, styles("label", bold=True))
            if spec.kind == "calculated":
                w.formula(f"B{r}", "1-B28", risk.book_credibility, styles("calc", "pct"))
                w.text(f"C{r}", spec.note, styles("formula", border=1, border_color="#D5DBE5"))
                continue
            w.value(f"B{r}", getattr(risk, spec.name), styles("input", INPUT_FORMATS.get(spec.kind)))
            rule = _data_validation(spec)
            if rule:
                w.ws.data_validation(f"B{r}", rule)
            note_style = styles("label", font_color=MUTED, indent=1)
            if spec.name in note_formulas:
                w.formula(f"C{r}", note_formulas[spec.name], notes[spec.name], note_style)
            else:
                w.value(f"C{r}", spec.note, note_style)


def _note_formulas(ctx: BuildContext) -> dict[str, str]:
    trade = ctx.reference.trade_rates
    match = f"MATCH({x.exact_text(cell('trade_code'))},{x.column(trade.name, trade.key_label)},0)"

    def factor_note(book_field: str, label: str) -> str:
        factor = L.book(book_field)
        return f'IF(ISNUMBER({factor}),"{label} "&FIXED({factor},2),"{label} #N/A – not in table")'

    return {
        "trade_code": (
            f'IFERROR(INDEX({x.column(trade.name, trade.description_label)},{match})&" · base rate "&'
            f'FIXED(INDEX({x.column(trade.name, trade.value_label)},{match}),2)&" per £1,000",'
            f'"#N/A – not in {trade.name}")'
        ),
        "limit_of_indemnity": factor_note("limit_factor", "Limit factor"),
        "deductible": factor_note("deductible_factor", "Deductible factor"),
        "coverage_territory": factor_note("territory_factor", "Territory factor (drives Book Rating)"),
        "risk_quality": factor_note("risk_management_factor", "Risk management factor"),
    }


def _live_pricing(ctx: BuildContext, w: SheetWriter) -> None:
    styles, p = w.styles, ctx.result.pricing
    w.section(f"E{L.LIVE_PRICING_ROW}:H{L.LIVE_PRICING_ROW}", "Live pricing (linked to the Pricing Engine)")
    rows = [
        ("Book expected claims", "book_expected_claims", p.book_expected_claims, "gbp"),
        ("Experience expected claims", "experience_expected_claims", p.experience_expected_claims, "gbp"),
        ("Blended expected claims", "blended_expected_claims", p.blended_expected_claims, "gbp"),
        ("Technical premium", "technical_premium", p.technical_premium, "gbp2"),
        ("Final quoted premium", "final_quoted_premium", p.final_quoted_premium, "gbp2"),
        ("Expected loss ratio", "expected_loss_ratio", p.expected_loss_ratio, "pct"),
        ("Quote status", "quote_status", p.quote_status, None),
    ]
    for offset, (label, field, expected, kind) in enumerate(rows, start=L.LIVE_PRICING_ROW + 1):
        strong = field in ("final_quoted_premium", "quote_status")
        w.merge(f"E{offset}:F{offset}", label, styles("label", bold=strong))
        w.formula(f"G{offset}", L.pricing(field), expected, styles("calc", kind, bold=strong, align="right"))
        w.red_when(f"G{offset}", f"ISERROR(G{offset})")
    w.status_colours(f"G{L.LIVE_PRICING_ROW + len(rows)}", "VALID", "INVALID")


def _checks(ctx: BuildContext, w: SheetWriter) -> dict[str, int]:
    styles, report = w.styles, ctx.result.validation
    formulas = check_formulas(ctx)
    for column, title in zip("EFGH", ("Validation Check", "Location", "Status", "Message")):
        w.value(f"{column}{L.CHECKS_HEADER_ROW}", title, styles("header"))
    rows: dict[str, int] = {}
    for offset, check in enumerate(report.checks):
        r = L.CHECKS_FIRST_ROW + offset
        rows[check.code] = r
        formula = formulas[check.code]
        if formula.description:
            w.formula(f"E{r}", formula.description, check.description, styles("label"))
        else:
            w.value(f"E{r}", check.description, styles("label"))
        w.value(f"F{r}", check.location, styles("label", font_color=MUTED))
        w.formula(f"G{r}", x.status(formula.condition), "PASS" if check.passed else "FAIL", styles("label", bold=True, align="center"))
        message = f'IF(G{r}="PASS","OK",IFERROR({formula.message},{x.literal("Failed: " + check.description)}))'
        w.formula(f"H{r}", message, check.message, styles("label", font_color=MUTED))
    first, last = L.CHECKS_FIRST_ROW, L.CHECKS_FIRST_ROW + len(report.checks) - 1
    w.status_colours(f"G{first}:G{last}", "PASS", "FAIL")
    w.red_when(f"E{first}:F{last}", f'$G{first}="FAIL"')
    w.red_when(f"H{first}:H{last}", f'$G{first}="FAIL"')
    ctx.workbook.define_name(L.VALIDATION_CHECKS, f"={x.ref(L.RISK_INPUT, f'$G${first}:$G${last}')}")

    summary = last + 1
    passed = len(report.checks) - report.error_count
    w.merge(f"E{summary}:F{summary}", "Checks passed", styles("label", bold=True))
    w.merge_formula(
        f"G{summary}:H{summary}",
        f'COUNTIF({L.VALIDATION_CHECKS},"PASS")&"/"&ROWS({L.VALIDATION_CHECKS})&" passed"',
        f"{passed}/{len(report.checks)} passed",
        styles("calc", bold=True),
    )
    return rows


def _parameters(ctx: BuildContext, w: SheetWriter) -> None:
    styles = w.styles
    top = PARAMETERS_ROW
    w.section(f"E{top}:H{top}", "Validation parameters (yellow = editable assumptions) and lists")
    parameters = [
        ("Underwriter adjustment minimum", L.UW_ADJ_MIN, UNDERWRITER_ADJUSTMENT_MIN, "pct0", "Underwriter authority band"),
        ("Underwriter adjustment maximum", L.UW_ADJ_MAX, UNDERWRITER_ADJUSTMENT_MAX, "pct0", "Underwriter authority band"),
        ("Claims lookback (years)", L.CLAIMS_LOOKBACK, CLAIMS_LOOKBACK_YEARS, "integer",
         "Older claims years are treated as typos"),
        ("Money tolerance (GBP)", L.MONEY_TOLERANCE, MONEY_TOLERANCE, "gbp3",
         "Large vs incurred claims are compared to the penny"),
    ]
    r = top + 1
    for label, name, value, kind, note in parameters:
        w.merge(f"E{r}:F{r}", label, styles("label", bold=True))
        w.value(f"G{r}", value, styles("assume", kind))
        w.value(f"H{r}", note, styles("label", font_color=MUTED))
        ctx.workbook.define_name(name, f"={x.ref(L.RISK_INPUT, f'$G${r}')}")
        r += 1
    for label, name, items in (
        ("Business types (B10 dropdown)", L.TRANSACTION_TYPES_LIST, TRANSACTION_TYPES),
        ("Products (B21 dropdown)", L.PRODUCTS_LIST, SUPPORTED_PRODUCTS),
    ):
        first = r
        for item in items:
            w.merge(f"E{r}:F{r}", label if r == first else "", styles("label", bold=True))
            w.value(f"G{r}", item, styles("ref"))
            w.value(f"H{r}", "Reference list" if r == first else "", styles("label", font_color=MUTED))
            r += 1
        ctx.workbook.define_name(name, f"={x.ref(L.RISK_INPUT, f'$G${first}:$G${r - 1}')}")


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    w.title_block("H")
    w.ws.set_column("A:A", 32)
    w.ws.set_column("B:B", 24)
    w.ws.set_column("C:C", 48)
    w.ws.set_column("D:D", 2)
    w.ws.set_column("E:E", 54)
    w.ws.set_column("F:F", 24)
    w.ws.set_column("G:G", 14)
    w.ws.set_column("H:H", 78)
    w.ws.set_default_row(17)
    w.ws.freeze_panes(3, 0)
    _inputs(ctx, w)
    _live_pricing(ctx, w)
    rows = _checks(ctx, w)
    _parameters(ctx, w)
    for code, fields in CHECK_INPUTS.items():
        for field in fields:
            w.red_when(cell(field), f'$G${rows[code]}="FAIL"')
