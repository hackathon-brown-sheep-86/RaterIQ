"""Scenario Analysis worksheet (Section 16): eight independent what-if scenarios.

Each scenario changes a rating *input* (risk input, claims history or an inflation
assumption) and re-runs the complete rating chain, so the book or experience components
are recalculated instead of adjusting the final premium arbitrarily. Every scenario starts
from the base inputs, so scenarios never affect one another.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from rateriq.config import ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY
from rateriq.engine.formulas import div, iferror
from rateriq.engine.rating import rate
from rateriq.formatting import gbp, pct
from rateriq.models import ReferenceData, ScenarioResult, WorkbookInputs

HIGH_DEDUCTIBLE = 25_000.0
LOW_DEDUCTIBLE = 1_000.0
HIGH_LIMIT = 10_000_000.0
ADVERSE_CLAIMS_LOADING = 0.30
INFLATION_SHIFT = 0.02


@dataclass(frozen=True, slots=True)
class ScenarioCase:
    inputs: WorkbookInputs
    reference: ReferenceData
    change: str


@dataclass(frozen=True, slots=True)
class ScenarioDefinition:
    key: str
    name: str
    component: str
    build: Callable[[WorkbookInputs, ReferenceData], ScenarioCase]


def _with_risk(inputs: WorkbookInputs, **changes: object) -> WorkbookInputs:
    return inputs.model_copy(update={"risk_input": inputs.risk_input.model_copy(update=changes)})


def _base_case(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
    return ScenarioCase(inputs, reference, "Current risk input and claims history")


def _improved_risk_management(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
    """One risk-quality grade better (the next lower factor), e.g. Average -> Good."""
    current = inputs.risk_input.risk_quality
    factor = reference.risk_factors.lookup(current)
    better = [row for row in reference.risk_factors.rows if factor is not None and row.value < factor]
    if not better:
        return ScenarioCase(inputs, reference, f"Risk quality '{current}' cannot be improved further")
    target = max(better, key=lambda row: row.value).key
    return ScenarioCase(_with_risk(inputs, risk_quality=target), reference, f"Risk quality {current} → {target}")


def _poor_risk_management(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
    """Risk quality assessed at the worst grade in tblRiskFactors (Poor)."""
    current = inputs.risk_input.risk_quality
    target = max(reference.risk_factors.rows, key=lambda row: row.value).key
    return ScenarioCase(_with_risk(inputs, risk_quality=target), reference, f"Risk quality {current} → {target}")


def _set_deductible(amount: float) -> Callable[[WorkbookInputs, ReferenceData], ScenarioCase]:
    def build(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
        change = f"Deductible {gbp(inputs.risk_input.deductible)} → {gbp(amount)}"
        return ScenarioCase(_with_risk(inputs, deductible=amount), reference, change)

    return build


def _set_limit(amount: float) -> Callable[[WorkbookInputs, ReferenceData], ScenarioCase]:
    def build(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
        change = f"Limit of indemnity {gbp(inputs.risk_input.limit_of_indemnity)} → {gbp(amount)}"
        return ScenarioCase(_with_risk(inputs, limit_of_indemnity=amount), reference, change)

    return build


def _adverse_claims(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
    """Historical claim amounts +30% (large claims scale too, so they stay a subset of incurred)."""
    factor = 1 + ADVERSE_CLAIMS_LOADING
    claims = tuple(
        claim.model_copy(
            update={
                "paid_claims": claim.paid_claims * factor,
                "outstanding_claims": claim.outstanding_claims * factor,
                "large_claims": claim.large_claims * factor,
            }
        )
        for claim in inputs.claims_history
    )
    change = f"Paid, outstanding and large claims {pct(ADVERSE_CLAIMS_LOADING, 0)} higher in every policy year"
    return ScenarioCase(inputs.model_copy(update={"claims_history": claims}), reference, change)


def _higher_inflation(inputs: WorkbookInputs, reference: ReferenceData) -> ScenarioCase:
    shifted = reference.with_inflation_shift(INFLATION_SHIFT)
    parts = []
    for key in (ATTRITIONAL_INFLATION_KEY, LARGE_CLAIMS_INFLATION_KEY):
        old, new = reference.inflation_rates.lookup(key), shifted.inflation_rates.lookup(key)
        parts.append(f"{key} {pct(old)} → {pct(new)}")
    return ScenarioCase(inputs, shifted, "Inflation " + "; ".join(parts))


SCENARIOS: tuple[ScenarioDefinition, ...] = (
    ScenarioDefinition("base", "Base Case", "Base", _base_case),
    ScenarioDefinition("improved_risk_management", "Improved Risk Management", "Book", _improved_risk_management),
    ScenarioDefinition("poor_risk_management", "Poor Risk Management", "Book", _poor_risk_management),
    ScenarioDefinition("deductible_25k", "Increased Deductible to GBP 25,000", "Book", _set_deductible(HIGH_DEDUCTIBLE)),
    ScenarioDefinition("deductible_1k", "Reduced Deductible to GBP 1,000", "Book", _set_deductible(LOW_DEDUCTIBLE)),
    ScenarioDefinition("limit_10m", "Higher Coverage Limit to GBP 10 million", "Book", _set_limit(HIGH_LIMIT)),
    ScenarioDefinition("adverse_claims", "Adverse Claims Experience: +30%", "Experience", _adverse_claims),
    ScenarioDefinition(
        "higher_inflation", "Higher Claims Inflation: +2 percentage points", "Experience", _higher_inflation
    ),
)


def run_scenarios(inputs: WorkbookInputs, reference: ReferenceData) -> tuple[ScenarioResult, ...]:
    cases = [(definition, definition.build(inputs, reference)) for definition in SCENARIOS]
    outcomes = {definition.key: rate(case.inputs, case.reference) for definition, case in cases}
    base_premium = outcomes["base"].pricing.final_quoted_premium
    results = []
    for definition, case in cases:
        pricing = outcomes[definition.key].pricing
        difference = pricing.final_quoted_premium - base_premium
        results.append(
            ScenarioResult(
                key=definition.key,
                name=definition.name,
                component=definition.component,
                change=case.change,
                book_expected_claims=pricing.book_expected_claims,
                experience_expected_claims=pricing.experience_expected_claims,
                blended_expected_claims=pricing.blended_expected_claims,
                technical_premium=pricing.technical_premium,
                quoted_premium=pricing.final_quoted_premium,
                premium_difference=difference,
                percentage_difference=iferror(div(difference, base_premium)),
                is_valid=outcomes[definition.key].validation.is_valid,
            )
        )
    return tuple(results)
