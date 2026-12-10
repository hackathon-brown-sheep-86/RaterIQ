"""HTML worksheet pages. Editable sheets post back, update the session workbook and redirect."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from rateriq.engine import rate_workbook
from rateriq.models import ReferenceData
from rateriq.web.forms import parse_claims_history, parse_risk_input
from rateriq.web.presenters import sheet_context
from rateriq.web.session import SessionStore
from rateriq.web.sheets import SHEETS_BY_SLUG, Sheet
from rateriq.web.templating import templates

router = APIRouter(include_in_schema=False)

HOME_SHEET = "instructions"


def _store(request: Request) -> SessionStore:
    return request.app.state.sessions


def _reference(request: Request) -> ReferenceData:
    return request.app.state.reference


def render_sheet(
    request: Request, sheet: Sheet, *, status_code: int = 200, form_errors: dict[str, str] | None = None
) -> HTMLResponse:
    reference = _reference(request)
    inputs = _store(request).get(request.state.session_id)
    workbook = rate_workbook(inputs, reference)
    context = {
        "sheet": sheet,
        "wb": workbook,
        "risk": inputs.risk_input,
        "ref": reference,
        "form_errors": form_errors or {},
        **sheet_context(sheet, workbook, reference),
    }
    return templates.TemplateResponse(request, sheet.template, context, status_code=status_code)


@router.get("/")
def home() -> RedirectResponse:
    return RedirectResponse(SHEETS_BY_SLUG[HOME_SHEET].url, status_code=307)


@router.get("/sheets/{slug}", response_class=HTMLResponse)
def sheet_page(request: Request, slug: str) -> HTMLResponse:
    sheet = SHEETS_BY_SLUG.get(slug)
    if sheet is None:
        raise HTTPException(status_code=404, detail=f"Unknown worksheet '{slug}'")
    return render_sheet(request, sheet)


@router.post("/sheets/risk-input")
async def save_risk_input(request: Request) -> Response:
    sheet = SHEETS_BY_SLUG["risk-input"]
    risk, errors = parse_risk_input(await request.form())
    if risk is None:
        return render_sheet(request, sheet, status_code=422, form_errors=errors)
    _store(request).update(request.state.session_id, lambda inputs: inputs.model_copy(update={"risk_input": risk}))
    return RedirectResponse(sheet.url, status_code=303)


@router.post("/sheets/claims-history")
async def save_claims_history(request: Request) -> Response:
    sheet = SHEETS_BY_SLUG["claims-history"]
    claims, errors = parse_claims_history(await request.form())
    if claims is None:
        return render_sheet(request, sheet, status_code=422, form_errors=errors)
    _store(request).update(request.state.session_id, lambda inputs: inputs.model_copy(update={"claims_history": claims}))
    return RedirectResponse(sheet.url, status_code=303)


@router.post("/workbook/reset")
async def reset_workbook(request: Request) -> RedirectResponse:
    form = await request.form()
    requested = str(form.get("next", ""))
    # Only redirect back to a known worksheet (no open redirects).
    target = next((sheet.url for sheet in SHEETS_BY_SLUG.values() if sheet.url == requested), None)
    _store(request).reset(request.state.session_id)
    return RedirectResponse(target or SHEETS_BY_SLUG["risk-input"].url, status_code=303)
