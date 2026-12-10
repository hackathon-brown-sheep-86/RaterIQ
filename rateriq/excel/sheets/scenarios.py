"""16. Scenario Analysis (Section 16): eight independent what-if scenarios recalculated from their drivers.

Each scenario row changes one driver (risk quality, limit, deductible, claims loading or inflation)
and re-rates the book or experience component from the rating tables and the adjusted claims -
nothing is applied to the final premium directly. Yellow drivers are editable assumptions.
"""

from __future__ import annotations

from rateriq.engine.scenarios import (
    ADVERSE_CLAIMS_LOADING,
    HIGH_DEDUCTIBLE,
    HIGH_LIMIT,
    INFLATION_SHIFT,
    LOW_DEDUCTIBLE,
)
from rateriq.excel import expressions as x
from rateriq.excel import layout as L
from rateriq.excel.context import BuildContext, ScenarioRun
from rateriq.excel.styles import MUTED
from rateriq.web.sheets import Sheet

RESULT_HEADERS = (
    "#", "Scenario", "Re-rated", "Change Applied", "Book Claims", "Experience Claims", "Blended Claims",
    "Technical Premium", "Quoted Premium", "Premium Difference", "% Difference", "Status",
)
DRIVER_HEADERS = (
    "#", "Scenario", "Risk Quality", "Limit of Indemnity", "Deductible", "Claims Loading", "Inflation Shift",
    "Risk Factor", "Limit Factor", "Deductible Factor", "Adjusted Book Rate", "Book Claims",
    "Adjusted Ultimate Claims", "Experience Loss Rate", "Experience Claims", "Blended Claims",
    "Technical Premium", "Quoted Premium", "Failed Checks",
)
# Driver overrides (the editable yellow cells) per scenario: column -> value.
OVERRIDES = {
    "deductible_25k": {"E": HIGH_DEDUCTIBLE},
    "deductible_1k": {"E": LOW_DEDUCTIBLE},
    "limit_10m": {"D": HIGH_LIMIT},
    "adverse_claims": {"F": ADVERSE_CLAIMS_LOADING},
    "higher_inflation": {"G": INFLATION_SHIFT},
}
RECONCILED = "✔ Base Case reconciles to the Pricing Engine"
NOT_RECONCILED = "✖ Base Case does not reconcile to the Pricing Engine"


def driver_row(index: int) -> int:
    return L.SCENARIO_DRIVERS_FIRST_ROW + index


def result_row(index: int) -> int:
    return L.SCENARIO_RESULTS_FIRST_ROW + index


def _blank_or(cell: str) -> str:
    return f'IF(ISBLANK({cell}),"",{cell})'


def _scenario_names(rows: dict[str, int]) -> dict[str, str]:
    """Scenario names follow their (editable) drivers; with the default drivers they read as the spec."""
    return {
        "deductible_25k": f'"Increased Deductible to GBP "&FIXED(E{rows["deductible_25k"]},0)',
        "deductible_1k": f'"Reduced Deductible to GBP "&FIXED(E{rows["deductible_1k"]},0)',
        "limit_10m": (
            f'"Higher Coverage Limit to GBP "&IF(MOD(D{rows["limit_10m"]},1000000)=0,'
            f'FIXED(D{rows["limit_10m"]}/1000000,0)&" million",FIXED(D{rows["limit_10m"]},0))'
        ),
        "adverse_claims": f'"Adverse Claims Experience: +"&ROUND(F{rows["adverse_claims"]}*100,6)&"%"',
        "higher_inflation": f'"Higher Claims Inflation: +"&ROUND(G{rows["higher_inflation"]}*100,6)&" percentage points"',
    }


def _changes(rows: dict[str, int], base: int) -> dict[str, str]:
    deductible, limit = L.risk("deductible", absolute=True), L.risk("limit_of_indemnity", absolute=True)
    attritional = x.ref(L.CLAIMS_ADJUSTMENT, f"$F${L.CLAIMS_FIRST_ROW}")
    large = x.ref(L.CLAIMS_ADJUSTMENT, f"$G${L.CLAIMS_FIRST_ROW}")
    shift = f"G{rows['higher_inflation']}"
    improved, poor = rows["improved_risk_management"], rows["poor_risk_management"]

    def money_change(label: str, current: str, new: str) -> str:
        return f'"{label} "&IF(ISBLANK({current}),"#N/A",{x.gbp_text(current)})&" → "&{x.gbp_text(new)}'

    def inflation(label: str, rate: str) -> str:
        return f'"{label} "&{x.or_na(x.pct_text(rate))}&" → "&{x.or_na(x.pct_text(f"{rate}+{shift}"))}'

    return {
        "improved_risk_management": (
            f'IF(C{improved}=C{base},"Risk quality \'"&C{base}&"\' cannot be improved further",'
            f'"Risk quality "&C{base}&" → "&C{improved})'
        ),
        "poor_risk_management": f'"Risk quality "&C{base}&" → "&C{poor}',
        "deductible_25k": money_change("Deductible", deductible, f"E{rows['deductible_25k']}"),
        "deductible_1k": money_change("Deductible", deductible, f"E{rows['deductible_1k']}"),
        "limit_10m": money_change("Limit of indemnity", limit, f"D{rows['limit_10m']}"),
        "adverse_claims": (
            f'"Paid, outstanding and large claims "&FIXED(F{rows["adverse_claims"]}*100,0)&"% higher in every policy year"'
        ),
        "higher_inflation": f'"Inflation "&{inflation("Attritional", attritional)}&"; "&{inflation("Large Claims", large)}',
    }


def _failed_checks(ctx: BuildContext, key: str, r: int, check_rows: dict[str, int]) -> str:
    """Failed validation checks for a scenario: the base failures, re-testing the check its driver changes."""
    failures = f'COUNTIF({L.VALIDATION_CHECKS},"FAIL")'

    def retest(code: str, still_fails: str) -> str:
        base_status = x.ref(L.RISK_INPUT, f"${L.CHECK_STATUS_COLUMN}${check_rows[code]}")
        return f'{failures}-({base_status}="FAIL")+({still_fails})'

    n = ctx.claims_count
    if key in ("improved_risk_management", "poor_risk_management"):
        return retest("risk_quality", f"NOT(ISNUMBER(H{r}))")
    if key in ("deductible_25k", "deductible_1k"):
        return retest("deductible", f"NOT(ISNUMBER(J{r}))")
    if key == "limit_10m":
        return retest("limit_of_indemnity", f"NOT(ISNUMBER(I{r}))")
    if key == "adverse_claims":
        scale = f"(1+F{r})"
        paid, outstanding, large = (L.claims_range(L.CLAIMS_HISTORY, column, n) for column in "CDF")
        exceeds = f"SUMPRODUCT(--({large}*{scale}-({paid}*{scale}+{outstanding}*{scale})>{L.MONEY_TOLERANCE}))>0"
        return retest("large_claims", exceeds)
    return failures


def _adjusted_ultimate(ctx: BuildContext, r: int) -> str:
    """Re-trend and re-develop every policy year with this row's claims loading and inflation shift."""
    n = ctx.claims_count
    attritional, large, years, att_rate, large_rate, development = (
        L.claims_range(L.CLAIMS_ADJUSTMENT, column, n) for column in "DCEFGL"
    )
    loading = f"(1+F{r})"
    return (
        f"SUMPRODUCT(({attritional}*{loading}*(1+{att_rate}+G{r})^{years}"
        f"+{large}*{loading}*(1+{large_rate}+G{r})^{years})*{development})"
    )


def _drivers(ctx: BuildContext, w, runs: tuple[ScenarioRun, ...], check_rows: dict[str, int]) -> dict[str, int]:
    styles, ref = w.styles, ctx.reference
    rows = {run.definition.key: driver_row(index) for index, run in enumerate(runs)}
    base = rows["base"]
    total = L.claims_total_row(ctx.claims_count)
    turnover = L.risk("annual_turnover", absolute=True)
    risk_factor = x.column(ref.risk_factors.name, ref.risk_factors.value_label)
    risk_names = x.column(ref.risk_factors.name, ref.risk_factors.key_label)
    pricing = {field: L.pricing(field) for field in L.PRICING_ROWS}

    w.section(f"A{L.SCENARIO_DRIVERS_HEADER_ROW - 1}:S{L.SCENARIO_DRIVERS_HEADER_ROW - 1}",
              "Scenario drivers and recalculation - yellow cells are editable assumptions")
    for index, header in enumerate(DRIVER_HEADERS):
        w.value(f"{chr(65 + index)}{L.SCENARIO_DRIVERS_HEADER_ROW}", header, styles("header"))
    w.ws.set_row(L.SCENARIO_DRIVERS_HEADER_ROW - 1, 32)

    for index, run in enumerate(runs):
        key, r = run.definition.key, rows[run.definition.key]
        scenario_risk, scenario = run.case.inputs.risk_input, run.result
        w.value(f"A{r}", index + 1, styles("label", align="center"))
        w.formula(f"B{r}", f"B{result_row(index)}", run.summary.name, styles("label", bold=True))

        if key == "base":
            w.formula(f"C{r}", _blank_or(L.risk("risk_quality", absolute=True)), scenario_risk.risk_quality, styles("calc"))
            limit, deductible = scenario_risk.limit_of_indemnity, scenario_risk.deductible
            w.formula(f"D{r}", _blank_or(L.risk("limit_of_indemnity", absolute=True)), "" if limit is None else limit, styles("calc", "gbp"))
            w.formula(f"E{r}", _blank_or(L.risk("deductible", absolute=True)), "" if deductible is None else deductible, styles("calc", "gbp"))
        else:
            if key == "improved_risk_management":
                better = f'LARGE({risk_factor},COUNTIF({risk_factor},">="&H{base})+1)'
                formula = f"IFERROR(INDEX({risk_names},MATCH({better},{risk_factor},0)),C{base})"
            elif key == "poor_risk_management":
                formula = f"INDEX({risk_names},MATCH(MAX({risk_factor}),{risk_factor},0))"
            else:
                formula = f"C{base}"
            w.formula(f"C{r}", formula, scenario_risk.risk_quality, styles("calc"))
            for column, field in (("D", "limit_of_indemnity"), ("E", "deductible")):
                override = OVERRIDES.get(key, {}).get(column)
                if override is not None:
                    w.value(f"{column}{r}", override, styles("assume", "gbp"))
                else:
                    value = getattr(scenario_risk, field)
                    w.formula(f"{column}{r}", f"{column}{base}", "" if value is None else value, styles("calc", "gbp"))
        for column in ("F", "G"):
            override = OVERRIDES.get(key, {}).get(column)
            w.value(f"{column}{r}", override if override is not None else 0, styles("assume" if override is not None else "label", "pct"))

        book = scenario.book
        w.formula(f"H{r}", x.lookup_text(f"C{r}", ref.risk_factors.name, ref.risk_factors.key_label, ref.risk_factors.value_label),
                  book.risk_management_factor, styles("calc", "factor"))
        limits, deductibles = ref.limit_factors, ref.deductible_factors
        w.formula(f"I{r}", f'IF(D{r}="",NA(),INDEX({x.column(limits.name, limits.value_label)},MATCH(D{r},{x.column(limits.name, limits.key_label)},0)))',
                  book.limit_factor, styles("calc", "factor"))
        w.formula(f"J{r}", f'IF(E{r}="",NA(),INDEX({x.column(deductibles.name, deductibles.value_label)},MATCH(E{r},{x.column(deductibles.name, deductibles.key_label)},0)))',
                  book.deductible_factor, styles("calc", "factor"))
        w.formula(f"K{r}", f"PRODUCT({L.book('trade_base_rate')},{L.book('territory_factor')},I{r},J{r},H{r})",
                  book.adjusted_book_rate, styles("calc", "rate"))
        w.formula(f"L{r}", f"K{r}*{turnover}/1000", book.expected_claims, styles("calc", "gbp"))
        w.formula(f"M{r}", _adjusted_ultimate(ctx, r), scenario.claims_adjustment.totals.adjusted_ultimate, styles("calc", "gbp"))
        historical_turnover = x.ref(L.CLAIMS_ADJUSTMENT, f"$N${total}")
        w.formula(f"N{r}", f"IFERROR(M{r}/{historical_turnover}*1000,0)", scenario.experience.experience_loss_rate, styles("calc", "rate"))
        w.formula(f"O{r}", f"N{r}*{turnover}/1000", scenario.experience.expected_claims, styles("calc", "gbp"))
        w.formula(f"P{r}", f"L{r}*{pricing['book_credibility']}+O{r}*{pricing['experience_credibility']}",
                  scenario.pricing.blended_expected_claims, styles("calc", "gbp"))
        expense, profit = pricing["expense_ratio"], pricing["profit_ratio"]
        w.formula(f"Q{r}", f"IF(ROUND({expense}+{profit},9)<1,IFERROR(P{r}/(1-{expense}-{profit}),0),0)",
                  scenario.pricing.technical_premium, styles("calc", "gbp2"))
        w.formula(f"R{r}", f"Q{r}*(1+{pricing['underwriter_adjustment']})", scenario.pricing.final_quoted_premium,
                  styles("calc", "gbp2", bold=True))
        w.formula(f"S{r}", _failed_checks(ctx, key, r, check_rows), scenario.validation.error_count,
                  styles("calc", "integer", align="center"))
    last = driver_row(len(runs) - 1)
    w.red_when(f"H{base}:R{last}", f"ISERROR(H{base})")
    return rows


def _results(ctx: BuildContext, w, runs: tuple[ScenarioRun, ...], rows: dict[str, int]) -> None:
    styles = w.styles
    names, changes = _scenario_names(rows), _changes(rows, rows["base"])
    base_premium = f"$I${result_row(0)}"
    w.section("A4:L4", "Scenario results")
    for index, header in enumerate(RESULT_HEADERS):
        w.value(f"{chr(65 + index)}{L.SCENARIO_RESULTS_HEADER_ROW}", header, styles("header"))
    w.ws.set_row(L.SCENARIO_RESULTS_HEADER_ROW - 1, 32)
    for index, run in enumerate(runs):
        key, r, d, s = run.definition.key, result_row(index), rows[run.definition.key], run.summary
        strong = {"bold": True} if key == "base" else {}
        w.value(f"A{r}", index + 1, styles("label", align="center"))
        if key in names:
            w.formula(f"B{r}", names[key], s.name, styles("label", bold=True, text_wrap=True))
        else:
            w.value(f"B{r}", s.name, styles("label", bold=True, text_wrap=True))
        w.value(f"C{r}", s.component, styles("label", **strong))
        if key in changes:
            w.formula(f"D{r}", changes[key], s.change, styles("label", font_color=MUTED, text_wrap=True))
        else:
            w.value(f"D{r}", s.change, styles("label", font_color=MUTED, text_wrap=True, **strong))
        values = [
            ("E", f"L{d}", s.book_expected_claims, "gbp"),
            ("F", f"O{d}", s.experience_expected_claims, "gbp"),
            ("G", f"P{d}", s.blended_expected_claims, "gbp"),
            ("H", f"Q{d}", s.technical_premium, "gbp2"),
            ("I", f"R{d}", s.quoted_premium, "gbp2"),
            ("J", f"I{r}-{base_premium}", s.premium_difference, "signed_gbp"),
            ("K", f"IFERROR(J{r}/{base_premium},0)", s.percentage_difference, "signed_pct"),
            ("L", f'IF(S{d}=0,"Valid","Invalid")', "Valid" if s.is_valid else "Invalid", None),
        ]
        for column, formula, expected, kind in values:
            align = {"align": "center"} if column == "L" else {}
            w.formula(f"{column}{r}", formula, expected, styles("calc", kind, bold=column == "I" or key == "base", **align))
        w.ws.set_row(r - 1, 30)
    first, last = result_row(0), result_row(len(runs) - 1)
    w.red_when(f"E{first}:I{last}", f"ISERROR(E{first})")
    for name, condition in (("up", f"=$J{first}>0.005"), ("down", f"=$J{first}<-0.005")):
        w.ws.conditional_format(
            f"J{first}:K{last}", {"type": "formula", "criteria": condition, "format": styles.conditional(name)}
        )
    w.status_colours(f"L{first}:L{last}", "Valid", "Invalid")

    note = last + 1
    w.merge(f"A{note}:H{note}", "Differences are measured against the Base Case quoted premium. Red scenarios increase "
            "the premium; green scenarios reduce it.", styles("note"))
    base = runs[0].summary.quoted_premium
    reconciled = abs(base - ctx.result.pricing.final_quoted_premium) < 0.005
    w.merge_formula(
        f"I{note}:L{note}",
        f'IF(ABS({base_premium}-{L.pricing("final_quoted_premium")})<0.005,"{RECONCILED}","{NOT_RECONCILED}")',
        RECONCILED if reconciled else NOT_RECONCILED,
        styles("plain", bold=True, align="right"),
    )
    w.status_colours(f"I{note}", RECONCILED, NOT_RECONCILED)


def build(ctx: BuildContext, sheet: Sheet) -> None:
    w = ctx.add_sheet(sheet)
    w.title_block("S")
    for columns, width in {"A:A": 5, "B:B": 34, "C:C": 14, "D:D": 44, "E:S": 15}.items():
        w.ws.set_column(columns, width)
    w.ws.set_row(2, 30)
    w.merge(
        "A3:L3",
        "Each scenario changes one rating driver and re-rates the book or experience component from the rating "
        "tables and adjusted claims - no arbitrary adjustment is applied to the final premium. Scenarios are "
        "independent of each other.",
        w.styles("note"),
    )
    check_rows = {check.code: L.CHECKS_FIRST_ROW + i for i, check in enumerate(ctx.result.validation.checks)}
    rows = _drivers(ctx, w, ctx.runs, check_rows)
    _results(ctx, w, ctx.runs, rows)
    w.ws.freeze_panes(L.SCENARIO_RESULTS_HEADER_ROW, 2)
