"""Rate a batch: one result per policy (cached by input values) and portfolio totals.

Ratings are cached because they depend only on a policy's inputs and the rating tables, so
after an edit only the edited policy is rated again. Portfolio totals include valid quotes
only: an invalid quote is not a premium that can be offered.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache

from rateriq.bulk.batch import Batch, BatchPolicy
from rateriq.engine import SCENARIOS, rate, run_scenarios
from rateriq.engine.formulas import div, iferror
from rateriq.models import RatingResult, ReferenceData, RiskInput, ScenarioResult, TableRow, WorkbookInputs


@lru_cache(maxsize=4096)
def rate_policy(inputs: WorkbookInputs, reference: ReferenceData) -> RatingResult:
    return rate(inputs, reference)


@lru_cache(maxsize=2048)
def policy_scenarios(inputs: WorkbookInputs, reference: ReferenceData) -> tuple[ScenarioResult, ...]:
    return run_scenarios(inputs, reference)


@dataclass(frozen=True, slots=True)
class PolicyRow:
    """One rated batch policy, as listed on the Bulk Rating page and in the results files."""

    index: int  # position in the batch (0-based)
    policy: BatchPolicy
    result: RatingResult
    trade: TableRow | None

    @property
    def risk(self) -> RiskInput:
        return self.policy.inputs.risk_input

    @property
    def valid(self) -> bool:
        return self.result.pricing.quote_valid

    @property
    def messages(self) -> tuple[str, ...]:
        return tuple(f"{check.location}: {check.message}" for check in self.result.validation.errors)


def policy_rows(batch: Batch, reference: ReferenceData) -> tuple[PolicyRow, ...]:
    return tuple(
        PolicyRow(
            index=index,
            policy=policy,
            result=rate_policy(policy.inputs, reference),
            trade=reference.trade_rates.find(policy.inputs.risk_input.trade_code),
        )
        for index, policy in enumerate(batch.policies)
    )


@dataclass(frozen=True, slots=True)
class TrendYear:
    policy_year: int
    incurred: float
    ultimate: float
    turnover: float

    @property
    def loss_rate(self) -> float:
        return iferror(div(self.ultimate, self.turnover)) * 1000


@dataclass(frozen=True, slots=True)
class ScenarioTotal:
    key: str
    name: str
    quoted_premium: float
    difference: float
    percentage: float


@dataclass(frozen=True, slots=True)
class TradeTotal:
    code: str
    industry: str
    policies: int
    final_quoted_premium: float


@dataclass(frozen=True, slots=True)
class Portfolio:
    """Totals across the batch; monetary totals and ratios cover valid quotes only."""

    filename: str
    policies: int
    valid: int
    invalid: int
    edited: int
    not_rated: int
    turnover: float
    book_expected_claims: float
    experience_expected_claims: float
    blended_expected_claims: float
    technical_premium: float
    final_quoted_premium: float
    expenses: float
    profit: float
    trend: tuple[TrendYear, ...]
    scenarios: tuple[ScenarioTotal, ...]
    trades: tuple[TradeTotal, ...]
    failures: tuple[tuple[str, int], ...]  # validation check -> number of policies failing it

    @property
    def expected_loss_ratio(self) -> float:
        return iferror(div(self.blended_expected_claims, self.final_quoted_premium))

    @property
    def premium_rate(self) -> float:
        return iferror(div(self.final_quoted_premium, self.turnover)) * 1000

    @property
    def average_premium(self) -> float:
        return iferror(div(self.final_quoted_premium, self.valid))

    average_experience_credibility: float = 0.0  # simple average across valid quotes


def _scenario_totals(valid: list[PolicyRow], reference: ReferenceData) -> tuple[ScenarioTotal, ...]:
    totals: dict[str, float] = {definition.key: 0.0 for definition in SCENARIOS}
    for row in valid:
        for scenario in policy_scenarios(row.policy.inputs, reference):
            totals[scenario.key] += scenario.quoted_premium
    base = totals["base"]
    return tuple(
        ScenarioTotal(
            key=definition.key,
            name=definition.name,
            quoted_premium=totals[definition.key],
            difference=totals[definition.key] - base,
            percentage=iferror(div(totals[definition.key] - base, base)),
        )
        for definition in SCENARIOS
    )


def build_portfolio(batch: Batch, rows: tuple[PolicyRow, ...], reference: ReferenceData, *, scenarios: bool = True) -> Portfolio:
    valid = [row for row in rows if row.valid]
    pricing = [row.result.pricing for row in valid]
    technical = sum(p.technical_premium for p in pricing)

    years: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for row in valid:
        for claim in row.result.claims_adjustment.rows:
            if claim.policy_year is not None:
                bucket = years[claim.policy_year]
                bucket[0] += claim.original_incurred
                bucket[1] += claim.adjusted_ultimate or 0.0
                bucket[2] += claim.historical_turnover
    trend = tuple(TrendYear(year, *years[year]) for year in sorted(years))

    by_trade: dict[str, list] = {}
    for row in valid:
        code = row.trade.key if row.trade else row.risk.trade_code
        entry = by_trade.setdefault(str(code), [row.trade.description if row.trade else "", 0, 0.0])
        entry[1] += 1
        entry[2] += row.result.pricing.final_quoted_premium
    trades = tuple(
        TradeTotal(code, industry, count, premium)
        for code, (industry, count, premium) in sorted(by_trade.items(), key=lambda item: -item[1][2])
    )

    failures = Counter(check.description for row in rows for check in row.result.validation.errors)
    return Portfolio(
        filename=batch.filename,
        policies=len(rows),
        valid=len(valid),
        invalid=len(rows) - len(valid),
        edited=batch.edited_count,
        not_rated=len(batch.rejected),
        turnover=sum(row.risk.annual_turnover or 0.0 for row in valid),
        book_expected_claims=sum(p.book_expected_claims or 0.0 for p in pricing),
        experience_expected_claims=sum(p.experience_expected_claims for p in pricing),
        blended_expected_claims=sum(p.blended_expected_claims or 0.0 for p in pricing),
        technical_premium=technical,
        final_quoted_premium=sum(p.final_quoted_premium for p in pricing),
        expenses=sum(p.technical_premium * p.expense_ratio for p in pricing),
        profit=sum(p.technical_premium * p.profit_ratio for p in pricing),
        trend=trend,
        scenarios=_scenario_totals(valid, reference) if scenarios else (),
        trades=trades,
        failures=tuple(failures.most_common()),
        average_experience_credibility=iferror(div(sum(p.experience_credibility for p in pricing), len(pricing))),
    )
