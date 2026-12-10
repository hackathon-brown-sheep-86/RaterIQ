"""Workbook orchestrator: the core rating chain plus scenarios and commentary."""

from __future__ import annotations

from dataclasses import replace

from rateriq.data import load_reference_data
from rateriq.engine.commentary import build_commentary
from rateriq.engine.rating import rate
from rateriq.engine.scenarios import run_scenarios
from rateriq.models import RatingResult, ReferenceData, WorkbookInputs


def rate_workbook(inputs: WorkbookInputs | None = None, reference: ReferenceData | None = None) -> RatingResult:
    """Recalculate the whole workbook - the equivalent of Excel recalculating after an edit."""
    inputs = inputs if inputs is not None else WorkbookInputs()
    reference = reference if reference is not None else load_reference_data()
    result = rate(inputs, reference)
    return replace(
        result,
        scenarios=run_scenarios(inputs, reference),
        commentary=build_commentary(result, reference),
    )
