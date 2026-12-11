"""HTML worksheet pages. Editable sheets post back, update the session workbook and redirect.

Each form posts the ``target`` it was rendered for (the single quote or one batch policy), so a
change goes to what the page showed. If that batch policy is gone, nothing changes (HTTP 409).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.datastructures import FormData

from rateriq.bulk import build_portfolio, policy_rows
from rateriq.engine import rate_workbook
from rateriq.models import ReferenceData
from rateriq.web.forms import parse_claims_history, parse_risk_input
from rateriq.web.presenters import batch_context, portfolio_charts, sheet_context
from rateriq.web.session import SessionStore, StaleTargetError
from rateriq.web.sheets import SHEETS, SHEETS_BY_SLUG, Sheet, sheet_url
from rateriq.web.templating import templates

router = APIRouter(include_in_schema=False)

HOME_SHEET = "instructions"
_GONE = "the batch policy it showed is no longer in this session (a new batch was uploaded, or the batch was cleared)"
STALE_SAVE = f"Your last change was not saved because this page is out of date: {_GONE}. Reload the page to continue."
STALE_RESET = f"Nothing was reverted because that page was out of date: {_GONE}."


def _store(request: Request) -> SessionStore:
    return request.app.state.sessions


def _reference(request: Request) -> ReferenceData:
    return request.app.state.reference


def _target(form: FormData) -> str | None:
    value = form.get("target")
    return value if isinstance(value, str) and value else None


def render_sheet(
    request: Request,
    sheet: Sheet,
    *,
    status_code: int = 200,
    form_errors: dict[str, str] | None = None,
    template: str | None = None,
    extra: dict[str, object] | None = None,
    target: str | None = None,
) -> HTMLResponse:
    """Render a worksheet for ``target`` (default: what the session shows); raises StaleTargetError if it is gone."""
    reference = _reference(request)
    state = _store(request).state(request.state.session_id).viewing(target)
    inputs = state.inputs  # the open bulk batch policy, or the session's single quote
    workbook = rate_workbook(inputs, reference)
    context = {
        "sheet": sheet,
        "wb": workbook,
        "risk": inputs.risk_input,
        "ref": reference,
        "form_errors": form_errors or {},
        **batch_context(state),
        **sheet_context(sheet, workbook, reference),
        **(extra or {}),
    }
    return templates.TemplateResponse(request, template or sheet.template, context, status_code=status_code)


@router.get("/")
def home() -> RedirectResponse:
    return RedirectResponse(SHEETS_BY_SLUG[HOME_SHEET].url, status_code=307)


@router.get("/sheets/{slug}", response_class=HTMLResponse)
def sheet_page(request: Request, slug: str, view: str = "policy") -> HTMLResponse:
    sheet = SHEETS_BY_SLUG.get(slug)
    if sheet is None:
        raise HTTPException(status_code=404, detail=f"Unknown worksheet '{slug}'")
    batch = _store(request).state(request.state.session_id).batch
    if slug == "dashboard" and view == "portfolio" and batch is not None:
        reference = _reference(request)
        portfolio = build_portfolio(batch, policy_rows(batch, reference), reference)
        extra = {"portfolio": portfolio, "charts": portfolio_charts(portfolio), "dashboard_view": "portfolio"}
        return render_sheet(request, sheet, template="sheets/dashboard_portfolio.html", extra=extra)
    return render_sheet(request, sheet)


async def _save_sheet(request: Request, sheet: Sheet, parse: Callable[[FormData], tuple], section: str) -> Response:
    form = await request.form()
    target = _target(form)
    value, errors = parse(form)
    try:
        if value is None:
            return render_sheet(request, sheet, status_code=422, form_errors=errors, target=target)
        _store(request).update(
            request.state.session_id, lambda inputs: inputs.model_copy(update={section: value}), target
        )
        if request.headers.get("X-Requested-With") == "fetch":
            return render_sheet(request, sheet, target=target)  # autosave: recalculated for the page's own policy
    except StaleTargetError:
        return render_sheet(request, sheet, status_code=409, extra={"notice": STALE_SAVE})
    return RedirectResponse(sheet.url, status_code=303)


@router.post("/sheets/risk-input")
async def save_risk_input(request: Request) -> Response:
    return await _save_sheet(request, SHEETS_BY_SLUG["risk-input"], parse_risk_input, "risk_input")


@router.post("/sheets/claims-history")
async def save_claims_history(request: Request) -> Response:
    return await _save_sheet(request, SHEETS_BY_SLUG["claims-history"], parse_claims_history, "claims_history")


@router.post("/workbook/reset")
async def reset_workbook(request: Request) -> Response:
    """Reset the single quote to the demo case, or revert a bulk policy to its uploaded values."""
    form = await request.form()
    url = sheet_url(form.get("next"), SHEETS_BY_SLUG["risk-input"].url)
    try:
        _store(request).reset(request.state.session_id, _target(form))
    except StaleTargetError:
        sheet = next(sheet for sheet in SHEETS if sheet.url == url)
        return render_sheet(request, sheet, status_code=409, extra={"notice": STALE_RESET})
    return RedirectResponse(url, status_code=303)
