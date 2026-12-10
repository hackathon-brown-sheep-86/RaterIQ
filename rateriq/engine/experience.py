"""Experience Rating worksheet (Section 13)."""

from __future__ import annotations

from rateriq.engine.formulas import div, iferror, mul
from rateriq.models import ClaimsAdjustmentResult, ExperienceRatingResult


def rate_experience(adjustment: ClaimsAdjustmentResult, current_turnover: float) -> ExperienceRatingResult:
    totals = adjustment.totals
    loss_rate = iferror(mul(div(totals.adjusted_ultimate, totals.historical_turnover), 1000))  # B9
    return ExperienceRatingResult(
        historical_incurred=totals.original_incurred,  # ='Claims Adjustment'!B10
        inflated_claims=totals.total_inflated,  # ='Claims Adjustment'!J10
        adjusted_ultimate_claims=totals.adjusted_ultimate,  # ='Claims Adjustment'!M10
        historical_turnover=totals.historical_turnover,  # ='Claims Adjustment'!N10
        experience_loss_rate=loss_rate,
        current_turnover=current_turnover,  # ='Risk Input'!B15
        expected_claims=loss_rate * current_turnover / 1000,  # =B9*B10/1000
    )
