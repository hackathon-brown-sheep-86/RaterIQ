"""Excel rater: the workbook follows the specification and every formula matches the Python engine."""

from __future__ import annotations

import json
import zipfile
from datetime import date

import pytest
from openpyxl import load_workbook

from rateriq.data import load_default_claims_history
from rateriq.engine import rate, rate_workbook
from rateriq.excel import build_workbook
from rateriq.excel.__main__ import main as excel_main
from rateriq.excel.verify import find_soffice, recalculate, verify_builds
from rateriq.models import RiskInput, WorkbookInputs
from rateriq.web.presenters import ADJUSTMENT_COLUMNS, book_rows, experience_rows, pricing_rows
from rateriq.web.sheets import SHEETS

needs_libreoffice = pytest.mark.skipif(find_soffice() is None, reason="LibreOffice (soffice) is not installed")
pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")
CLAIMS = load_default_claims_history()


def _claims(**changes_by_index: dict) -> tuple:
    return tuple(
        claim.model_copy(update=changes_by_index.get(f"y{index}", {})) for index, claim in enumerate(CLAIMS)
    )


def _inputs(claims: tuple | None = None, **risk: object) -> WorkbookInputs:
    inputs = WorkbookInputs(risk_input=RiskInput(**risk))
    return inputs if claims is None else inputs.model_copy(update={"claims_history": claims})


@pytest.fixture(scope="module")
def workbook_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("excel") / "Advanced_Liability_Pricing_Rater.xlsx"
    build_workbook(path)
    return path


@pytest.fixture(scope="module")
def formulas(workbook_path):
    return load_workbook(workbook_path)


def test_workbook_has_the_17_specified_worksheets_in_order(formulas):
    assert formulas.sheetnames == [
        "Instructions", "Dashboard", "Risk Input", "Trade Base Rates", "Territory Factors", "Limit Factors",
        "Deductible Factors", "Risk Factors", "Claims History", "Inflation Tables", "Development Factors",
        "Claims Adjustment", "Experience Rating", "Book Rating", "Pricing Engine", "Scenario Analysis", "Quote Summary",
    ]
    assert formulas.sheetnames == [sheet.title for sheet in SHEETS]


def test_reference_tables_are_named_excel_tables_starting_at_a4(formulas):
    expected = {
        "Trade Base Rates": ("tblTradeRates", "A4:C19"),
        "Territory Factors": ("tblTerritoryFactors", "A4:C9"),
        "Limit Factors": ("tblLimitFactors", "A4:B10"),
        "Deductible Factors": ("tblDeductibleFactors", "A4:B12"),
        "Risk Factors": ("tblRiskFactors", "A4:B9"),
        "Inflation Tables": ("tblInflationRates", "A4:C8"),
        "Development Factors": ("tblDevelopmentFactors", "A4:B9"),
    }
    for sheet, (name, cells) in expected.items():
        assert formulas[sheet].tables[name].ref == cells


def test_risk_input_cells_and_dropdowns_follow_the_specification(formulas):
    risk = formulas["Risk Input"]
    assert [risk[cell].value for cell in ("B5", "B6", "B8", "B9", "B10", "B24", "B27")] == [
        "ABC Manufacturing Ltd", "PL-2027-001", "T004", "UK", "Renewal", "UK", "Average"
    ]
    assert [risk[cell].value for cell in ("B15", "B22", "B23", "B28", "B30", "B31", "B33")] == [
        12_000_000, 5_000_000, 5_000, 0.4, 0.22, 0.1, 2027
    ]
    assert risk["B11"].value.date() == date(2027, 1, 1)
    assert risk["B29"].value == "=1-B28"
    dropdowns = {cell for rule in risk.data_validations.dataValidation if rule.type == "list" for cell in str(rule.sqref).split()}
    assert {"B8", "B9", "B22", "B23", "B27"} <= dropdowns


def test_calculation_sheets_use_the_specified_formulas(formulas):
    specified = {
        ("Experience Rating", "B5"): "='Claims Adjustment'!B10",
        ("Experience Rating", "B9"): "=IFERROR(B7/B8*1000,0)",
        ("Experience Rating", "B11"): "=B9*B10/1000",
        ("Book Rating", "B11"): "=PRODUCT(B5:B9)",
        ("Book Rating", "B14"): "=B11*B12/1000",
        ("Pricing Engine", "B11"): "=B5*B8+B6*B9",
        ("Pricing Engine", "B20"): "=B16*(1+B18)",
        ("Pricing Engine", "B22"): "=IFERROR(B11/B20,0)",
        ("Pricing Engine", "B23"): "=IFERROR(B20/'Risk Input'!B15*1000,0)",
        ("Claims Adjustment", "M5"): "=J5*L5",
        ("Claims Adjustment", "O10"): "=M10/N10*1000",
    }
    assert {key: formulas[key[0]][key[1]].value for key in specified} == specified


def test_web_rater_shows_the_workbooks_formulas(formulas, reference):
    result = rate_workbook()
    sheets = {
        "Experience Rating": experience_rows(result),
        "Book Rating": book_rows(result, reference),
        "Pricing Engine": pricing_rows(result),
    }
    for sheet, rows in sheets.items():
        for row in rows:
            if row.formula:
                assert formulas[sheet][row.cell].value == row.formula, (sheet, row.cell)
    for column in ADJUSTMENT_COLUMNS:
        assert formulas["Claims Adjustment"][f"{column.letter}5"].value == column.formula, column.letter


def test_dashboard_and_quote_summary_link_to_the_pricing_engine(workbook_path, formulas):
    quote = formulas["Quote Summary"]
    assert all(quote[f"C{row}"].value.startswith("='Pricing Engine'!") for row in range(23, 33))
    dashboard_kpis = [formulas["Dashboard"][cell].value for cell in ("H6", "K6", "B10", "E10", "H10", "K10")]
    assert all(value.startswith("='Pricing Engine'!") for value in dashboard_kpis)
    charts = [name for name in zipfile.ZipFile(workbook_path).namelist() if name.startswith("xl/charts/chart")]
    assert len(charts) == 4


def test_workbook_opens_showing_the_python_results(workbook_path):
    values = load_workbook(workbook_path, data_only=True)
    pricing = rate_workbook().pricing
    assert values["Pricing Engine"]["B20"].value == pytest.approx(pricing.final_quoted_premium)
    assert values["Pricing Engine"]["B25"].value == "VALID"
    assert values["Quote Summary"]["C30"].value == pytest.approx(pricing.final_quoted_premium)


def test_cli_writes_a_workbook_for_json_inputs(tmp_path, capsys):
    inputs = tmp_path / "risk.json"
    inputs.write_text(json.dumps({"risk_input": {"trade_code": "T005", "deductible": 25000}}), encoding="utf-8")
    output = tmp_path / "construction.xlsx"
    assert excel_main(["-o", str(output), "--inputs", str(inputs)]) == 0
    assert "VALID" in capsys.readouterr().out
    assert load_workbook(output)["Risk Input"]["B8"].value == "T005"


def test_an_empty_claims_history_is_rejected_instead_of_writing_a_broken_workbook(tmp_path, capsys):
    with pytest.raises(ValueError, match="at least one policy year"):
        build_workbook(tmp_path / "empty.xlsx", _inputs(claims=()))
    inputs = tmp_path / "no-claims.json"
    inputs.write_text(json.dumps({"claims_history": []}), encoding="utf-8")
    assert excel_main(["-o", str(tmp_path / "empty.xlsx"), "--inputs", str(inputs)]) == 2
    assert "at least one policy year" in capsys.readouterr().err


PARITY_CASES = {
    "demo": _inputs(),
    "construction": _inputs(
        trade_code="T005", coverage_territory="EU", limit_of_indemnity=10_000_000, deductible=25_000,
        risk_quality="Good", experience_credibility=0.5, underwriter_adjustment=0.075,
    ),
    "invalid_lookups": _inputs(
        trade_code="T999", territory="Atlantis", coverage_territory="Mars", limit_of_indemnity=3_000_000,
        risk_quality="Superb",
    ),
    "blank_inputs": _inputs(
        customer_name="", policy_reference="", deductible=None, annual_turnover=None, experience_credibility=None,
        expense_ratio=None, rating_year=None, number_of_locations=None,
    ),
    "loadings_dates_and_case": _inputs(
        trade_code="t004", risk_quality="excellent", expense_ratio=0.7, target_profit_ratio=0.3,
        underwriter_adjustment=-0.6, policy_end_date=date(2026, 6, 1), deductible=7_500.5, product="Motor",
    ),
    "claims_edge_cases": _inputs(
        claims=_claims(
            y0={"policy_year": 2003},
            y1={"paid_claims": 10_405.81, "outstanding_claims": 90_406.26, "large_claims": 100_812.07},
            y2={"paid_claims": -50.0, "policy_year": None},
            y3={"annual_turnover": 0.0, "claim_count": 0},
            y4={"large_claims": 30_000.0},
        )
    ),
    "three_policy_years": _inputs(claims=CLAIMS[2:], rating_year=2028, policy_start_date=date(2028, 1, 1),
                                  policy_end_date=date(2028, 12, 31)),
    # Excel's MATCH treats * ? ~ as wildcards; the workbook must still match literally like Python.
    "wildcard_codes": _inputs(trade_code="T00?", risk_quality="*", coverage_territory="U~K", transaction_type="Ren*"),
    # 22.4% + 77.6% typed into the web form sum to 0.9999999999999999 in floating point.
    "loadings_float_noise": _inputs(expense_ratio=22.4 / 100, target_profit_ratio=77.6 / 100),
}


@pytest.fixture(scope="module")
def parity_reports(tmp_path_factory):
    folder = tmp_path_factory.mktemp("parity")
    builds = [build_workbook(folder / f"{name}.xlsx", inputs) for name, inputs in PARITY_CASES.items()]
    return dict(zip(PARITY_CASES, verify_builds(builds)))


@needs_libreoffice
@pytest.mark.parametrize("case", PARITY_CASES)
def test_every_formula_recalculates_to_the_python_engine_value(parity_reports, case):
    report = parity_reports[case]
    assert report.checked > 500
    assert report.ok, report.summary()


@needs_libreoffice
def test_editing_inputs_inside_the_workbook_recalculates_like_python(tmp_path, reference):
    path = tmp_path / "edited.xlsx"
    build_workbook(path)
    book = load_workbook(path)
    book["Risk Input"]["B8"] = "T005"
    book["Risk Input"]["B23"] = 25_000
    book["Claims History"]["D9"] = 40_000
    book.save(path)
    (recalculated,) = recalculate([path], tmp_path / "out")
    values = load_workbook(recalculated, data_only=True)["Pricing Engine"]

    claims = _claims(y4={"outstanding_claims": 40_000.0})
    expected = rate(_inputs(claims=claims, trade_code="T005", deductible=25_000), reference).pricing
    assert values["B5"].value == pytest.approx(expected.book_expected_claims)
    assert values["B6"].value == pytest.approx(expected.experience_expected_claims)
    assert values["B20"].value == pytest.approx(expected.final_quoted_premium)
    assert values["B25"].value == expected.quote_status
