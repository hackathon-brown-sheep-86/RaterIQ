"""Underwriting commentary for the Quote Summary, generated from the calculated workbook."""

from __future__ import annotations

from rateriq.formatting import gbp, number, pct
from rateriq.models import RatingResult, ReferenceData

COMMENTARY_SLOTS = 9


def commentary_notes(result: RatingResult, reference: ReferenceData) -> tuple[str, ...]:
    """Every candidate note in a fixed order, with "" where a note does not apply.

    The fixed slots let the Excel workbook rebuild each note in its own cell.
    """
    risk = result.inputs.risk_input
    book, experience, pricing = result.book, result.experience, result.pricing

    if result.validation.is_valid:
        validity = "All input validation checks passed - the quotation is valid for issue."
    else:
        validity = (
            f"{result.validation.error_count} validation check(s) failed - the quotation is NOT valid "
            "and must not be issued until they are resolved."
        )

    trade = reference.trade_rates.find(risk.trade_code)
    if book.adjusted_book_rate is not None and trade is not None:
        book_note = (
            f"Book rating: {trade.description} ({trade.key}) base rate of {number(trade.value)} per £1,000 turnover, "
            f"adjusted to {number(book.adjusted_book_rate, 4)} for territory, limit, deductible and risk "
            f"management, giving book expected claims of {gbp(book.expected_claims)}."
        )
    else:
        book_note = "Book rating is incomplete because one or more rating factors could not be found."

    experience_note = ""
    years = [row.policy_year for row in result.claims_history.rows if row.policy_year is not None]
    if years and experience.adjusted_ultimate_claims is not None:
        experience_note = (
            f"Experience rating: {len(years)} years of claims ({min(years)}-{max(years)}) with incurred claims of "
            f"{gbp(experience.historical_incurred)}, trended and developed to adjusted ultimate claims of "
            f"{gbp(experience.adjusted_ultimate_claims)} - an adjusted loss rate of "
            f"{number(experience.experience_loss_rate, 4)} per £1,000 turnover."
        )

    relativity_note = ""
    if book.adjusted_book_rate and experience.experience_loss_rate:
        relativity = experience.experience_loss_rate / book.adjusted_book_rate - 1
        if abs(relativity) < 0.0005:
            relativity_note = "Claims experience is in line with the adjusted book rate."
        else:
            direction = "worse" if relativity > 0 else "better"
            relativity_note = f"Claims experience is {pct(abs(relativity))} {direction} than the adjusted book rate."

    large_note = ""
    large = [(row.policy_year, row.large_claims) for row in result.claims_history.rows if row.large_claims > 0]
    if large:
        detail = ", ".join(f"{gbp(amount)} in {year}" for year, amount in large)
        large_note = f"Large claims ({detail}) are trended separately at the large-claims inflation rate."

    adjustment = pricing.underwriter_adjustment
    if adjustment > 0:
        adjustment_note = f"An underwriter loading of {pct(adjustment)} has been applied."
    elif adjustment < 0:
        adjustment_note = f"An underwriter discount of {pct(-adjustment)} has been applied."
    else:
        adjustment_note = "No underwriter adjustment has been applied."

    return (
        validity,
        book_note,
        experience_note,
        relativity_note,
        large_note,
        f"Credibility weighting of {pct(pricing.experience_credibility, 0)} experience and "
        f"{pct(pricing.book_credibility, 0)} book gives blended expected claims of "
        f"{gbp(pricing.blended_expected_claims)}.",
        f"Technical premium of {gbp(pricing.technical_premium, 2)} loads blended claims for a "
        f"{pct(pricing.expense_ratio)} expense ratio and {pct(pricing.profit_ratio)} target profit.",
        adjustment_note,
        f"Expected loss ratio {pct(pricing.expected_loss_ratio)}; premium rate "
        f"{number(pricing.premium_rate, 4)} per £1,000 turnover.",
    )


def build_commentary(result: RatingResult, reference: ReferenceData) -> tuple[str, ...]:
    return tuple(note for note in commentary_notes(result, reference) if note)
