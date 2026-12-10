"""Claims History worksheet (Section 9): derived columns and the totals row."""

from __future__ import annotations

from collections.abc import Sequence

from rateriq.engine.formulas import div, iferror, mul
from rateriq.models import ClaimsHistoryResult, ClaimsHistoryRow, ClaimYear


def _history_row(
    policy_year: int | None,
    claim_count: int,
    paid_claims: float,
    outstanding_claims: float,
    large_claims: float,
    annual_turnover: float,
) -> ClaimsHistoryRow:
    incurred = paid_claims + outstanding_claims  # =Paid Claims + Outstanding Claims
    return ClaimsHistoryRow(
        policy_year=policy_year,
        claim_count=claim_count,
        paid_claims=paid_claims,
        outstanding_claims=outstanding_claims,
        incurred_claims=incurred,
        large_claims=large_claims,
        annual_turnover=annual_turnover,
        # Claim-free years and zero turnover show 0 rather than a #DIV/0! error.
        claim_frequency=iferror(mul(div(claim_count, annual_turnover), 1_000_000)),
        average_claim_cost=iferror(div(incurred, claim_count)),
    )


def summarise_claims_history(claims: Sequence[ClaimYear]) -> ClaimsHistoryResult:
    rows = tuple(
        _history_row(
            claim.policy_year,
            claim.claim_count,
            claim.paid_claims,
            claim.outstanding_claims,
            claim.large_claims,
            claim.annual_turnover,
        )
        for claim in claims
    )
    totals = _history_row(
        None,
        sum(row.claim_count for row in rows),
        sum(row.paid_claims for row in rows),
        sum(row.outstanding_claims for row in rows),
        sum(row.large_claims for row in rows),
        sum(row.annual_turnover for row in rows),
    )
    return ClaimsHistoryResult(rows=rows, totals=totals)
