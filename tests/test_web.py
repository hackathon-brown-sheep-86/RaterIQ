"""Web application behaviour: worksheet pages, editable sheets, sessions and the JSON API."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from rateriq.models import RiskInput, WorkbookInputs
from rateriq.web.app import create_app
from rateriq.web.forms import risk_input_values
from rateriq.web.sheets import SHEETS


def _header_premium(html: str) -> str:
    return re.search(r"Final quoted premium <strong>(.*?)</strong>", html).group(1)


def _claims_form() -> dict[str, str]:
    return {
        f"claims-{index}-{field}": str(value)
        for index, claim in enumerate(WorkbookInputs().claims_history)
        for field, value in claim.model_dump().items()
    }


@pytest.mark.parametrize("sheet", SHEETS, ids=[sheet.slug for sheet in SHEETS])
def test_every_worksheet_renders(client, sheet):
    response = client.get(sheet.url)
    assert response.status_code == 200
    assert f"<h1>{sheet.title}</h1>" in response.text


def test_workbook_has_seventeen_worksheets_in_specification_order():
    assert [sheet.number for sheet in SHEETS] == list(range(1, 18))
    assert [sheet.title for sheet in SHEETS][:3] == ["Instructions", "Dashboard", "Risk Input"]
    assert SHEETS[-1].title == "Quote Summary"


def test_risk_input_edit_recalculates_the_workbook(client):
    form = risk_input_values(RiskInput())
    form.update(trade_code="T005", deductible="25000", experience_credibility="50")
    response = client.post("/sheets/risk-input", data=form)
    assert response.status_code == 200  # 303 redirect back to the sheet
    assert _header_premium(response.text) == "£74,473.06"
    assert re.search(r'data-live="cell-book_credibility">50\.0%<', response.text)


def test_unreadable_risk_input_is_rejected_without_saving(client):
    form = risk_input_values(RiskInput())
    form["annual_turnover"] = "twelve million"
    response = client.post("/sheets/risk-input", data=form)
    assert response.status_code == 422
    assert "Annual Turnover must be a number" in response.text
    assert _header_premium(client.get("/sheets/dashboard").text) == "£59,479.62"


def test_out_of_range_rating_year_is_rejected_and_never_breaks_the_workbook(client):
    form = risk_input_values(RiskInput())
    form["rating_year"] = "20277"  # typo for 2027 - would overflow the inflation formula
    response = client.post("/sheets/risk-input", data=form)
    assert response.status_code == 422
    assert "Rating Year: Input should be less than or equal to 2100" in response.text
    assert _header_premium(client.get("/sheets/dashboard").text) == "£59,479.62"
    assert client.post("/api/rate", json={"risk_input": {"rating_year": 20277}}).status_code == 422


def test_claims_history_edit_updates_experience_rating(client):
    before = client.get("/sheets/experience-rating").text
    form = _claims_form()
    form["claims-4-outstanding_claims"] = "60000"
    assert client.post("/sheets/claims-history", data=form).status_code == 200
    after = client.get("/sheets/experience-rating").text
    assert _header_premium(after) != _header_premium(before)


def test_blank_claim_amounts_behave_like_empty_cells(client):
    form = _claims_form()
    form["claims-0-paid_claims"] = ""
    response = client.post("/sheets/claims-history", data=form)
    assert response.status_code == 200
    assert 'value="0"' in response.text


def test_sessions_are_isolated(client):
    other = TestClient(client.app)
    form = risk_input_values(RiskInput())
    form["trade_code"] = "T001"
    client.post("/sheets/risk-input", data=form)
    assert _header_premium(other.get("/sheets/dashboard").text) == "£59,479.62"
    assert _header_premium(client.get("/sheets/dashboard").text) != "£59,479.62"


def test_reset_restores_defaults_and_only_redirects_to_worksheets(client):
    form = risk_input_values(RiskInput())
    form["trade_code"] = "T001"
    client.post("/sheets/risk-input", data=form)
    response = client.post("/workbook/reset", data={"next": "https://example.com"}, follow_redirects=False)
    assert response.headers["location"] == "/sheets/risk-input"
    assert _header_premium(client.get("/sheets/dashboard").text) == "£59,479.62"


def test_unknown_worksheet_is_404(client):
    assert client.get("/sheets/not-a-sheet").status_code == 404


def test_api_rates_partial_inputs_over_the_demo_case(client):
    response = client.post("/api/rate", json={"risk_input": {"trade_code": "T005", "deductible": 25000}})
    assert response.status_code == 200
    body = response.json()
    assert body["book"]["trade_base_rate"] == 5.80
    assert body["book"]["deductible_factor"] == 0.83
    assert body["pricing"]["quote_valid"] is True
    assert len(body["scenarios"]) == 8


def test_api_reports_invalid_quotes_and_rejects_unknown_fields(client):
    invalid = client.post("/api/rate", json={"risk_input": {"coverage_territory": "Mars"}}).json()
    assert invalid["pricing"]["quote_valid"] is False
    assert invalid["book"]["territory_factor"] is None
    assert client.post("/api/rate", json={"risk_input": {"trade": "T005"}}).status_code == 422


def test_api_reference_data_and_defaults(client):
    tables = client.get("/api/reference-data").json()
    assert tables["trade_rates"]["name"] == "tblTradeRates"
    assert len(tables) == 7
    defaults = client.get("/api/defaults").json()
    assert client.post("/api/rate", json=defaults).json()["pricing"]["final_quoted_premium"] == pytest.approx(59_479.62, abs=0.01)


def test_app_factory_accepts_custom_reference_data(reference):
    tweaked = reference.with_inflation_shift(0.05)
    with TestClient(create_app(reference=tweaked)) as custom:
        assert _header_premium(custom.get("/sheets/dashboard").text) != "£59,479.62"
