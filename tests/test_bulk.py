"""Bulk rating: CSV parsing, batch navigation in the worksheets, write-back edits, portfolio and downloads."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from rateriq.bulk import Batch, BulkFileError, parse_policies_csv
from rateriq.bulk.columns import input_columns
from rateriq.bulk.export import template_csv
from rateriq.config import BULK_MAX_FILE_BYTES
from rateriq.engine import rate
from rateriq.excel.verify import find_soffice, recalculate, values_match
from rateriq.formatting import gbp
from rateriq.models import RiskInput, WorkbookInputs
from rateriq.web.forms import risk_input_values
from rateriq.web.routes.bulk import SAMPLE_FILE
from rateriq.web.session import SessionStore

pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")
SAMPLE = SAMPLE_FILE.read_bytes()


def _template_rows() -> list[list[str]]:
    return list(csv.reader(io.StringIO(template_csv())))


def _csv_bytes(rows: list[list[str]], delimiter: str = ",", encoding: str = "utf-8") -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer, delimiter=delimiter).writerows(rows)
    return buffer.getvalue().encode(encoding)


def _header_premium(html: str) -> str:
    return re.search(r"Final quoted premium <strong>(.*?)</strong>", html).group(1)


def _batch_reference(html: str) -> str:
    return re.search(r'data-live="batch-policy">\s*<strong>(.*?)</strong>', html).group(1)


# --------------------------------------------------------------------------- parsing


def test_sample_file_has_20_policies_with_two_deliberate_errors(reference):
    parsed = parse_policies_csv(SAMPLE)
    assert (len(parsed.policies), parsed.rejected, parsed.warnings) == (20, (), ())
    results = {p.inputs.risk_input.policy_reference: rate(p.inputs, reference) for p in parsed.policies}
    invalid = {ref: [c.code for c in r.validation.errors] for ref, r in results.items() if not r.pricing.quote_valid}
    assert invalid == {"PL-2027-119": ["trade_code"], "PL-2027-120": ["large_claims"]}
    assert {len(p.inputs.claims_history) for p in parsed.policies} == {3, 5}  # new business has 3 years


def test_50_policy_test_file_downloads_with_the_mistakes_listed_in_the_readme(client, reference):
    content = client.get("/bulk/sample-50.csv").content
    assert content.startswith(b"\xef\xbb\xbf") and not content[3:].startswith(b"\xef\xbb\xbf")  # one byte-order mark
    parsed = parse_policies_csv(content)
    assert [(error.row, error.reference) for error in parsed.rejected] == [(18, "PL-2027-217"), (45, "PL-2027-244")]
    results = {p.inputs.risk_input.policy_reference: rate(p.inputs, reference) for p in parsed.policies}
    invalid = {ref: [c.code for c in r.validation.errors] for ref, r in results.items() if not r.pricing.quote_valid}
    assert (len(results), invalid) == (48, {
        "PL-2027-207": ["trade_code"], "PL-2027-213": ["loadings"], "PL-2027-222": ["policy_period"],
        "PL-2027-226": ["customer_name"], "PL-2027-231": ["underwriter_adjustment"], "PL-2027-238": ["large_claims"],
    })


def test_template_reads_back_as_the_demo_case():
    (policy,) = parse_policies_csv(template_csv().encode()).policies
    assert policy.inputs == WorkbookInputs()
    assert policy.row == 2


def test_labels_any_column_order_semicolons_and_excel_formats_are_accepted():
    header, values = _template_rows()
    labels = {"customer_name": "Customer Name", "transaction_type": "Business Type (New / Renewal)",
              "annual_turnover": "Annual Turnover", "claims_1_paid_claims": "Claims 1 Paid Claims"}
    edited = dict(zip(header, values)) | {
        "annual_turnover": "£12,000,000",
        "experience_credibility": "0.4",
        "policy_start_date": "01/01/2027",
        "claims_1_paid_claims": "£24,850",
    }
    columns = list(reversed(header))
    rows = [[labels.get(name, name) for name in columns], [edited[name] for name in columns]]
    (policy,) = parse_policies_csv(_csv_bytes(rows, delimiter=";", encoding="cp1252")).policies
    assert policy.inputs == WorkbookInputs()


def test_a_percentage_without_a_sign_is_a_fraction_so_22_is_caught_as_2200_percent(reference):
    header, values = _template_rows()
    values[header.index("expense_ratio")] = "22"
    (policy,) = parse_policies_csv(_csv_bytes([header, values])).policies
    assert policy.inputs.risk_input.expense_ratio == 22
    assert "loadings" in {check.code for check in rate(policy.inputs, reference).validation.errors}


def test_unreadable_rows_are_reported_and_every_other_row_is_rated():
    header, values = _template_rows()
    bad = list(values)
    bad[header.index("annual_turnover")] = "twelve million"
    bad[header.index("claims_1_paid_claims")] = "24850,50"  # a decimal comma would otherwise read as 2,485,050
    bad[header.index("claims_2_paid_claims")] = "n/a"
    bad[header.index("policy_reference")] = "PL-BAD"
    parsed = parse_policies_csv(_csv_bytes([header, values, bad, [], values]))
    assert [policy.row for policy in parsed.policies] == [2, 5]
    (error,) = parsed.rejected
    assert (error.row, error.reference) == (3, "PL-BAD")
    assert error.messages == (
        "annual_turnover must be a number (found 'twelve million').",
        "claims_1_paid_claims must use a full stop for decimals; commas may only separate thousands (found '24850,50').",
        "claims_2_paid_claims must be a number (found 'n/a').",
    )
    assert "Policy references used more than once: PL-2027-001 (rows 2, 5)." in parsed.warnings


@pytest.mark.parametrize(
    ("make_file", "message"),
    [
        (lambda h, v: _csv_bytes([[c for c in h if c != "trade_code"], v[:3] + v[4:]]), "Missing columns: trade_code."),
        (lambda h, v: _csv_bytes([h[:-1], v[:-1]]), "Claims year 5 is missing columns: claims_5_annual_turnover."),
        (lambda h, v: _csv_bytes([[c for c in h if not c.startswith("claims_")]]), "No claims-history columns found"),
        (lambda h, v: _csv_bytes([h + ["Trade Code"], v + ["T001"]]), "Column 'Trade Code' appears more than once"),
        (lambda h, v: _csv_bytes([h]), "The file has a header row but no policies."),
        (lambda h, v: _csv_bytes([h, v, v, v]), "The file has 3 policies; the limit is 2 per upload."),
        (lambda h, v: b"PK\x03\x04 not really a workbook", "This looks like an Excel workbook."),
        (lambda h, v: _csv_bytes([h, v], encoding="utf-16")[:-1], "The file could not be read as UTF-16"),
        (lambda h, v: b"   \r\n", "The file is empty."),
    ],
    ids=["missing-column", "partial-claims-year", "no-claims", "duplicate", "no-rows", "too-many", "xlsx", "utf16", "empty"],
)
def test_file_level_problems_reject_the_whole_file(make_file, message):
    header, values = _template_rows()
    with pytest.raises(BulkFileError) as error:
        parse_policies_csv(make_file(header, values), max_policies=2)
    assert any(item.startswith(message) for item in error.value.messages), error.value.messages


# --------------------------------------------------------------------------- web


@pytest.fixture
def loaded(client):
    response = client.post("/bulk/upload", files={"file": ("portfolio.csv", SAMPLE, "text/csv")}, follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/bulk")
    return client


def test_upload_lists_every_policy_with_its_status(loaded):
    page = loaded.get("/bulk").text
    assert page.count('name="policy"') == 20
    assert "✔ 18 valid" in page and "✖ 2 invalid" in page
    assert "Trade code &#39;T016&#39; is not in tblTradeRates." in page
    loaded.post("/bulk/open", data={"policy": "3"})
    page = loaded.get("/bulk").text  # still renders while a batch policy is open, with its row highlighted
    assert page.count('class="is-active"') == 1


def test_a_failed_upload_keeps_the_current_batch(loaded):
    response = loaded.post("/bulk/upload", files={"file": ("bad.csv", b"a,b\n1,2\n", "text/csv")})
    assert response.status_code == 422
    assert "the batch below is unchanged" in response.text
    assert response.text.count('name="policy"') == 20


def test_an_oversized_upload_is_refused_before_it_is_read(loaded):
    big = b"x" * (BULK_MAX_FILE_BYTES + 128 * 1024)
    response = loaded.post("/bulk/upload", files={"file": ("big.csv", big, "text/csv")})
    assert response.status_code == 413 and "larger than the 5 MB limit" in response.text
    body = b'--b\r\nContent-Disposition: form-data; name="file"; filename="big.csv"\r\n\r\n' + big + b"\r\n--b--\r\n"
    streamed = loaded.post("/bulk/upload", content=iter([body]), headers={"Content-Type": "multipart/form-data; boundary=b"})
    assert streamed.status_code == 413  # no Content-Length: the limit is enforced while the body is read
    assert loaded.get("/bulk").text.count('name="policy"') == 20


def test_opened_policy_drives_every_worksheet_and_navigation_moves_through_the_batch(loaded, reference):
    policies = parse_policies_csv(SAMPLE).policies
    response = loaded.post("/bulk/open", data={"policy": "0"}, follow_redirects=False)
    assert response.headers["location"] == "/sheets/dashboard"  # valid quote

    expected = gbp(rate(policies[0].inputs, reference).pricing.final_quoted_premium, 2)
    for slug in ("dashboard", "pricing-engine", "quote-summary"):
        page = loaded.get(f"/sheets/{slug}").text
        assert _header_premium(page) == expected
        assert _batch_reference(page) == "PL-2027-101"

    loaded.post("/bulk/step", data={"to": "2", "next": "/sheets/book-rating"})
    assert _batch_reference(loaded.get("/sheets/book-rating").text) == "PL-2027-102"
    loaded.post("/bulk/step", data={"to": "", "next": "/sheets/book-rating"})  # an emptied "Policy N" box
    assert _batch_reference(loaded.get("/sheets/book-rating").text) == "PL-2027-102"
    response = loaded.post("/bulk/step", data={"to": "20", "next": "https://example.com"}, follow_redirects=False)
    assert response.headers["location"] == "/sheets/dashboard"
    assert _batch_reference(loaded.get("/sheets/dashboard").text) == "PL-2027-120"

    loaded.post("/bulk/exit", data={"next": "/sheets/dashboard"})
    page = loaded.get("/sheets/dashboard").text
    assert "Bulk batch" not in page
    assert _header_premium(page) == "£59,479.62"  # the session's single quote is untouched


def test_edits_on_an_open_policy_are_written_back_to_the_batch_only(loaded):
    assert loaded.post("/bulk/open", data={"policy": "18"}, follow_redirects=False).headers["location"] == (
        "/sheets/risk-input"  # invalid quote: open where it can be fixed
    )
    risk = parse_policies_csv(SAMPLE).policies[18].inputs.risk_input
    form = risk_input_values(risk) | {"trade_code": "T014"}
    page = loaded.post("/sheets/risk-input", data=form).text
    assert "✔ Valid quote" in page and "Edited" in page
    # Autosave swaps only data-live regions, so the Edited pill and the Revert button must be live.
    assert re.search(r'data-live="batch-policy">\s*<strong>PL-2027-119</strong>[^<]*<span class="pill"[^>]*>Edited<', page)
    assert re.search(r'<button[^>]*data-live="revert-policy"(?![^>]*disabled)[^>]*>Revert policy<', page)

    bulk = loaded.get("/bulk").text
    assert "✔ 19 valid" in bulk and "1 edited in RaterIQ" in bulk
    rows = list(csv.DictReader(io.StringIO(loaded.get("/bulk/results.csv").content.decode("utf-8-sig"))))
    assert [(r["trade_code"], r["quote_status"], r["edited"]) for r in rows if r["policy_reference"] == "PL-2027-119"] == [
        ("T014", "VALID", "yes")
    ]
    assert sum(r["edited"] == "yes" for r in rows) == 1

    loaded.post("/workbook/reset", data={"next": "/sheets/risk-input"})  # "Revert policy"
    assert "✔ 18 valid" in loaded.get("/bulk").text
    loaded.post("/bulk/exit", data={"next": "/sheets/dashboard"})
    assert _header_premium(loaded.get("/sheets/dashboard").text) == "£59,479.62"


def test_changes_go_to_the_quote_or_policy_the_page_showed(loaded):
    # Another tab, or a ▶ click racing an autosave, can open a different policy after the page loaded.
    policies = parse_policies_csv(SAMPLE).policies
    loaded.post("/bulk/open", data={"policy": "0"})
    target = re.search(r'name="target" value="([^"]+)"', loaded.get("/sheets/risk-input").text).group(1)
    loaded.post("/bulk/step", data={"to": "2", "next": "/sheets/risk-input"})
    before = list(csv.DictReader(io.StringIO(loaded.get("/bulk/results.csv").content.decode("utf-8-sig"))))

    form = risk_input_values(policies[0].inputs.risk_input) | {"annual_turnover": "20000000", "target": target}
    response = loaded.post("/sheets/risk-input", data=form, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 200 and _batch_reference(response.text) == "PL-2027-101"  # the page's own policy
    quote = risk_input_values(RiskInput()) | {"customer_name": "My Own Quote Ltd", "target": "quote"}
    loaded.post("/sheets/risk-input", data=quote)

    rows = list(csv.DictReader(io.StringIO(loaded.get("/bulk/results.csv").content.decode("utf-8-sig"))))
    assert (rows[0]["annual_turnover"], rows[0]["edited"]) == ("20000000", "yes")
    assert rows[1:] == before[1:]
    assert _batch_reference(loaded.get("/sheets/risk-input").text) == "PL-2027-102"  # still the open policy

    loaded.post("/bulk/sample")  # a new upload: the policy the old page showed is gone
    response = loaded.post("/sheets/risk-input", data=form)
    assert response.status_code == 409 and "not saved because this page is out of date" in response.text
    response = loaded.post("/workbook/reset", data={"target": target, "next": "/sheets/dashboard"})
    assert response.status_code == 409 and "Nothing was reverted" in response.text
    assert 'value="My Own Quote Ltd"' in loaded.get("/sheets/risk-input").text  # the single quote is untouched
    assert "✔ 18 valid" in loaded.get("/bulk").text


def test_portfolio_dashboard_totals_the_valid_quotes(loaded, reference):
    results = [rate(p.inputs, reference) for p in parse_policies_csv(SAMPLE).policies]
    total = sum(r.pricing.final_quoted_premium for r in results if r.pricing.quote_valid)
    page = loaded.get("/sheets/dashboard?view=portfolio").text
    assert "Dashboard — Portfolio" in page
    assert re.search(r'Final Quoted Premium</div>\s*<div class="kpi-value">(.*?)</div>', page).group(1) == gbp(total)
    assert "2 of 20 quotes are invalid" in page


def test_results_neutralise_formulas_and_the_csv_can_be_uploaded_again(client):
    header, values = _template_rows()
    values[header.index("customer_name")] = '=HYPERLINK("http://example.com","x")'
    client.post("/bulk/upload", files={"file": ("=risky.csv", _csv_bytes([header, values]), "text/csv")})
    results = client.get("/bulk/results.csv").content
    rows = list(csv.DictReader(io.StringIO(results.decode("utf-8-sig"))))
    assert rows[0]["customer_name"].startswith("'=HYPERLINK")
    assert rows[0]["final_quoted_premium"] == "59479.62"
    book = load_workbook(io.BytesIO(client.get("/bulk/results.xlsx").content))
    uploaded = [cell for ws in book for row in ws.iter_rows() for cell in row
                if isinstance(cell.value, str) and ("risky" in cell.value or "HYPERLINK" in cell.value)]
    assert len(uploaded) == 3 and {cell.data_type for cell in uploaded} == {"s"}  # text, never a formula

    client.post("/bulk/upload", files={"file": ("again.csv", results, "text/csv")})
    assert client.get("/bulk/results.csv").content == results


@pytest.mark.skipif(find_soffice() is None, reason="LibreOffice (soffice) is not installed")
def test_results_workbook_formulas_recalculate_to_the_cached_values(loaded, tmp_path):
    path = tmp_path / "results.xlsx"
    path.write_bytes(loaded.get("/bulk/results.xlsx").content)
    (recalculated,) = recalculate([path], tmp_path / "out")
    formulas, cached, fresh = (load_workbook(p, data_only=d) for p, d in ((path, False), (path, True), (recalculated, True)))
    assert formulas.sheetnames == ["Bulk Results", "Portfolio"]
    cells = [(ws.title, c.coordinate) for ws in formulas for row in ws.iter_rows() for c in row
             if isinstance(c.value, str) and c.value.startswith("=")]
    assert len(cells) > 50
    mismatched = [(s, c) for s, c in cells if not values_match(fresh[s][c].value, cached[s][c].value)]
    assert mismatched == []


def test_only_the_most_recent_batches_are_kept_in_memory():
    store = SessionStore(max_batches=2)
    batch = Batch.from_file("b.csv", parse_policies_csv(template_csv().encode()))
    for session in ("first", "second", "third"):
        store.update_state(session, lambda state: state.with_batch(batch))
    assert [store.state(s).batch is not None for s in ("first", "second", "third")] == [False, True, True]
    assert store.state("first").quote == WorkbookInputs()


def test_input_columns_match_the_risk_input_sheet_and_five_claims_years():
    columns = input_columns()
    assert len(columns) == 22 + 5 * 6
    assert columns[:2] == ["customer_name", "policy_reference"] and columns[-1] == "claims_5_annual_turnover"
    assert Path(SAMPLE_FILE).name == "sample_bulk_policies.csv"
