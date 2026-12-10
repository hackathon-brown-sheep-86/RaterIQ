"""The core rating chain: Claims History -> Claims Adjustment -> Experience / Book -> Pricing Engine."""

from __future__ import annotations

from rateriq.engine.adjustment import adjust_claims
from rateriq.engine.book import rate_book
from rateriq.engine.claims import summarise_claims_history
from rateriq.engine.experience import rate_experience
from rateriq.engine.pricing import price
from rateriq.engine.validation import validate_inputs
from rateriq.models import RatingResult, ReferenceData, WorkbookInputs


def rate(inputs: WorkbookInputs, reference: ReferenceData) -> RatingResult:
    """Calculate every calculation worksheet for one set of inputs (no scenarios/commentary)."""
    risk = inputs.risk_input
    history = summarise_claims_history(inputs.claims_history)
    adjustment = adjust_claims(history, risk.rating_year, reference)
    experience = rate_experience(adjustment, risk.annual_turnover or 0.0)
    book = rate_book(risk, reference)
    validation = validate_inputs(inputs, reference, adjustment)
    pricing = price(book, experience, risk, quote_valid=validation.is_valid)
    return RatingResult(
        inputs=inputs,
        claims_history=history,
        claims_adjustment=adjustment,
        experience=experience,
        book=book,
        pricing=pricing,
        validation=validation,
    )
