"""JSON rating API - stateless: post inputs, receive the fully calculated workbook."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Request

from rateriq import __version__
from rateriq.engine import rate_workbook
from rateriq.models import RatingResult, RatingTable, WorkbookInputs

router = APIRouter(prefix="/api", tags=["Rating API"])

_EXAMPLE = {
    "risk_input": {"trade_code": "T005", "deductible": 25000, "experience_credibility": 0.5},
}


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/reference-data", response_model=dict[str, RatingTable])
def reference_data(request: Request) -> dict[str, RatingTable]:
    """All rating tables (Sections 4-8) and assumption tables (Sections 10-11)."""
    return request.app.state.reference.as_dict()


@router.get("/defaults", response_model=WorkbookInputs)
def defaults() -> WorkbookInputs:
    """The specification's demo case: Risk Input defaults plus the synthetic claims history."""
    return WorkbookInputs()


@router.post("/rate", response_model=RatingResult)
def rate(
    request: Request,
    inputs: Annotated[WorkbookInputs | None, Body(openapi_examples={"construction": {"value": _EXAMPLE}})] = None,
) -> RatingResult:
    """Rate a risk. Omitted fields/sections use the demo case; percentages are fractions (0.22 = 22%).

    The response contains every calculation worksheet, the validation report, the eight
    scenarios and the underwriting commentary. ``pricing.quote_valid`` is only true when
    every validation check passes.
    """
    return rate_workbook(inputs if inputs is not None else WorkbookInputs(), request.app.state.reference)
