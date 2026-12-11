"""Bulk Rating: upload a CSV of policies, browse them in the worksheets and download the results.

The batch lives in the browser session. Opening a policy makes every worksheet show it, and edits
on Risk Input and Claims History are written back to that policy. Navigation and other actions are
POST forms that redirect back (post/redirect/get), and redirects only go to known pages. Batch forms
post the id of the batch they show, so a page left open from an earlier upload changes nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path, PurePath

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.datastructures import FormData, UploadFile
from starlette.types import Message

from rateriq.bulk import Batch, BulkFileError, build_portfolio, parse_policies_csv, policy_rows
from rateriq.bulk.columns import CLAIM_FIELDS, RISK_FIELDS
from rateriq.bulk.export import download_name, results_csv, results_workbook, template_csv
from rateriq.bulk.rating import rate_policy
from rateriq.config import (
    BULK_MAX_CLAIM_YEARS,
    BULK_MAX_FILE_BYTES,
    BULK_MAX_POLICIES,
    BULK_TEMPLATE_CLAIM_YEARS,
    DATA_DIR,
)
from rateriq.models import ReferenceData
from rateriq.web.presenters import batch_context
from rateriq.web.session import SessionState, SessionStore
from rateriq.web.sheets import SHEETS_BY_SLUG, Sheet, sheet_url
from rateriq.web.templating import templates

router = APIRouter(include_in_schema=False)

BULK_URL = "/bulk"
SAMPLE_FILE = DATA_DIR / "sample_bulk_policies.csv"
SAMPLE_50_FILE = DATA_DIR / "sample_bulk_policies_50.csv"  # for testing uploads by hand: has deliberate mistakes
BULK_PAGE = Sheet(
    0, "bulk", "Bulk Rating", "bulk", "bulk.html",
    "Upload a CSV of policies to rate them all at once, then open any policy in the 17 worksheets.",
)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_MULTIPART_ALLOWANCE = 64 * 1024  # form boundaries and part headers around the file itself


def _store(request: Request) -> SessionStore:
    return request.app.state.sessions


def _reference(request: Request) -> ReferenceData:
    return request.app.state.reference


def _state(request: Request) -> SessionState:
    return _store(request).state(request.state.session_id)


def _change(request: Request, change: Callable[[SessionState], SessionState]) -> SessionState:
    return _store(request).update_state(request.state.session_id, change)


def _to_index(value: object) -> int | None:
    try:
        return int(str(value))
    except ValueError:
        return None


def _same_batch(state: SessionState, form: FormData) -> bool:
    """Whether the session still has the batch the posting page showed (forms send its ``batch`` id)."""
    requested = form.get("batch")
    return state.batch is not None and (requested is None or requested == state.batch.id)


class _BodyTooLarge(Exception):
    pass


def _limited(request: Request, limit: int) -> Request:
    """``request`` whose body stops being read (and spooled to disk) after ``limit`` bytes."""
    received = 0

    async def receive() -> Message:
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > limit:
            raise _BodyTooLarge
        return message

    return Request(request.scope, receive)


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _download(content: str | bytes, filename: str, media_type: str) -> Response:
    if isinstance(content, str):
        content = "\ufeff" + content  # byte-order mark: Excel then opens the CSV as UTF-8 (keeps the £ sign)
        media_type += "; charset=utf-8"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"}
    return Response(content, media_type=media_type, headers=headers)


def render_bulk(request: Request, *, status_code: int = 200, upload_errors: tuple[str, ...] = ()) -> HTMLResponse:
    state = _state(request)
    reference = _reference(request)
    rows = policy_rows(state.batch, reference) if state.batch is not None else ()
    portfolio = build_portfolio(state.batch, rows, reference, scenarios=False) if state.batch is not None else None
    context = {
        "sheet": BULK_PAGE,
        "rows": rows,
        "portfolio": portfolio,
        "upload_errors": upload_errors,
        "risk_fields": RISK_FIELDS,
        "claim_fields": CLAIM_FIELDS,
        "limits": {
            "policies": BULK_MAX_POLICIES,
            "megabytes": BULK_MAX_FILE_BYTES // (1024 * 1024),
            "claim_years": BULK_MAX_CLAIM_YEARS,
            "template_years": BULK_TEMPLATE_CLAIM_YEARS,
        },
        "sample_name": SAMPLE_FILE.name,
        **batch_context(state),
    }
    return templates.TemplateResponse(request, "bulk.html", context, status_code=status_code)


@router.get(BULK_URL, response_class=HTMLResponse)
def bulk_page(request: Request) -> HTMLResponse:
    return render_bulk(request)


@router.post(f"{BULK_URL}/upload")
async def upload_batch(request: Request) -> Response:
    too_large = f"The file is larger than the {BULK_MAX_FILE_BYTES // (1024 * 1024)} MB limit."
    limit = BULK_MAX_FILE_BYTES + _MULTIPART_ALLOWANCE
    if (_to_index(request.headers.get("content-length")) or 0) > limit:
        return render_bulk(request, status_code=413, upload_errors=(too_large,))
    try:
        async with _limited(request, limit).form(max_files=1, max_fields=10) as form:
            upload = form.get("file")
            if not isinstance(upload, UploadFile) or not upload.filename:
                return render_bulk(request, status_code=422, upload_errors=("Choose a CSV file to upload.",))
            data = await upload.read(BULK_MAX_FILE_BYTES + 1)
            filename = PurePath(upload.filename.replace("\\", "/")).name[:100] or "upload.csv"
    except _BodyTooLarge:
        return render_bulk(request, status_code=413, upload_errors=(too_large,))
    try:
        parsed = parse_policies_csv(data)
    except BulkFileError as exc:  # the previous batch, if any, is kept
        return render_bulk(request, status_code=422, upload_errors=exc.messages)
    batch = Batch.from_file(filename, parsed)
    _change(request, lambda state: state.with_batch(batch))
    return _redirect(BULK_URL)


@router.post(f"{BULK_URL}/sample")
def load_sample(request: Request) -> RedirectResponse:
    batch = Batch.from_file(SAMPLE_FILE.name, parse_policies_csv(SAMPLE_FILE.read_bytes()))
    _change(request, lambda state: state.with_batch(batch))
    return _redirect(BULK_URL)


@router.get(f"{BULK_URL}/template.csv")
def download_template() -> Response:
    return _download(template_csv(), "rateriq_bulk_template.csv", "text/csv")


def _download_data_file(path: Path) -> Response:
    # utf-8-sig drops a byte-order mark saved in the file; _download adds exactly one.
    return _download(path.read_bytes().decode("utf-8-sig"), path.name, "text/csv")


@router.get(f"{BULK_URL}/sample.csv")
def download_sample() -> Response:
    return _download_data_file(SAMPLE_FILE)


@router.get(f"{BULK_URL}/sample-50.csv")
def download_sample_50() -> Response:
    return _download_data_file(SAMPLE_50_FILE)


@router.get(f"{BULK_URL}/results.csv")
def download_results_csv(request: Request) -> Response:
    batch = _state(request).batch
    if batch is None:
        return _redirect(BULK_URL)
    rows = policy_rows(batch, _reference(request))
    return _download(results_csv(rows), download_name(batch.filename, "_results.csv"), "text/csv")


@router.get(f"{BULK_URL}/results.xlsx")
def download_results_xlsx(request: Request) -> Response:
    batch = _state(request).batch
    if batch is None:
        return _redirect(BULK_URL)
    reference = _reference(request)
    rows = policy_rows(batch, reference)
    content = results_workbook(batch, rows, build_portfolio(batch, rows, reference))
    return _download(content, download_name(batch.filename, "_results.xlsx"), XLSX)


@router.post(f"{BULK_URL}/open")
async def open_policy(request: Request) -> RedirectResponse:
    """Show a batch policy in the worksheets: the Dashboard if its quote is valid, else Risk Input."""
    form = await request.form()
    index = _to_index(form.get("policy"))
    state = _change(request, lambda state: state.open(index) if _same_batch(state, form) else state)
    if not _same_batch(state, form) or not state.viewing_batch:
        return _redirect(BULK_URL)
    valid = rate_policy(state.inputs, _reference(request)).pricing.quote_valid
    return _redirect(SHEETS_BY_SLUG["dashboard" if valid else "risk-input"].url)


@router.post(f"{BULK_URL}/step")
async def step_policy(request: Request) -> RedirectResponse:
    """Open policy number ``to`` (1-based; ◀ and ▶ send the neighbours), staying on the same worksheet."""
    form = await request.form()
    number = _to_index(form.get("to"))

    def change(state: SessionState) -> SessionState:
        if number is None or not _same_batch(state, form):
            return state  # e.g. an emptied "Policy N" box: stay on the current policy
        return state.open(min(max(number - 1, 0), len(state.batch.policies) - 1))

    state = _change(request, change)
    if not _same_batch(state, form):
        return _redirect(BULK_URL)  # the page was from a batch that has since been replaced or cleared
    return _redirect(sheet_url(form.get("next"), SHEETS_BY_SLUG["dashboard"].url))


@router.post(f"{BULK_URL}/exit")
async def exit_batch_view(request: Request) -> RedirectResponse:
    """Stop viewing batch policies: the worksheets show the single quote again."""
    form = await request.form()
    _change(request, lambda state: state.open(None))
    return _redirect(sheet_url(form.get("next"), SHEETS_BY_SLUG["dashboard"].url))


@router.post(f"{BULK_URL}/revert")
async def revert_batch(request: Request) -> RedirectResponse:
    """Undo every worksheet edit, restoring each policy to its uploaded values."""
    form = await request.form()
    _change(request, lambda state: replace(state, batch=state.batch.reverted()) if _same_batch(state, form) else state)
    return _redirect(BULK_URL)


@router.post(f"{BULK_URL}/clear")
async def clear_batch(request: Request) -> RedirectResponse:
    form = await request.form()
    _change(request, lambda state: state.with_batch(None) if _same_batch(state, form) else state)
    return _redirect(BULK_URL)
