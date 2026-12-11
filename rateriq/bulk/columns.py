"""The bulk CSV layout: one row per policy.

Columns are the Risk Input fields (``trade_code``, ``annual_turnover`` ...) followed by
claims-year column groups ``claims_1_policy_year`` ... ``claims_5_annual_turnover``. Headers
match case- and punctuation-insensitively, so the worksheet labels ("Annual Turnover",
"Claims 1 Paid Claims") work as well as the column names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rateriq.config import BULK_TEMPLATE_CLAIM_YEARS
from rateriq.models import WorkbookInputs
from rateriq.web.forms import CLAIM_INPUT_COLUMNS, FieldSpec, input_value, iter_input_fields

RISK_FIELDS: tuple[FieldSpec, ...] = tuple(iter_input_fields())
CLAIM_FIELDS: tuple[tuple[str, str, str], ...] = tuple(
    (name, label, kind) for name, label, kind, _column in CLAIM_INPUT_COLUMNS
)

# Calculated columns of the results CSV: skipped when a results file is uploaded again.
OUTPUT_COLUMNS: tuple[str, ...] = (
    "trade_base_rate",
    "territory_factor",
    "limit_factor",
    "deductible_factor",
    "risk_management_factor",
    "adjusted_book_rate",
    "book_expected_claims",
    "historical_incurred_claims",
    "adjusted_ultimate_claims",
    "experience_loss_rate",
    "experience_expected_claims",
    "blended_expected_claims",
    "technical_premium",
    "final_quoted_premium",
    "expected_loss_ratio",
    "premium_rate",
    "quote_status",
    "failed_checks",
    "validation_messages",
    "edited",
)
CALCULATED_COLUMNS = frozenset({"row", "book_credibility", *OUTPUT_COLUMNS})

_RISK_ALIASES = {
    "business_type_new_renewal": "transaction_type",
    "new_or_renewal": "transaction_type",
    "new_renewal": "transaction_type",
}
_CLAIM_ALIASES = {
    "year": "policy_year",
    "count": "claim_count",
    "paid": "paid_claims",
    "outstanding": "outstanding_claims",
    "large": "large_claims",
    "turnover": "annual_turnover",
}
_RISK_NAMES = frozenset(spec.name for spec in RISK_FIELDS)
_CLAIM_NAMES = frozenset(name for name, _label, _kind in CLAIM_FIELDS)
_CLAIM_HEADER = re.compile(r"(?:claims?|year|y)_?(\d{1,3})_(.+)")


@dataclass(frozen=True, slots=True)
class Column:
    """A recognised input column: a Risk Input field, or one field of a claims year (1-based)."""

    field: str
    year: int | None = None


def normalise_header(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def claim_column(year: int, field: str) -> str:
    return f"claims_{year}_{field}"


def classify(header: str) -> Column | None:
    """The input column a header refers to, or ``None`` if it is not an input column."""
    key = normalise_header(header)
    key = _RISK_ALIASES.get(key, key)
    if key in _RISK_NAMES:
        return Column(key)
    match = _CLAIM_HEADER.fullmatch(key)
    if match:
        field = _CLAIM_ALIASES.get(match.group(2), match.group(2))
        if field in _CLAIM_NAMES and int(match.group(1)) >= 1:
            return Column(field, int(match.group(1)))
    return None


def is_calculated(header: str) -> bool:
    return normalise_header(header) in CALCULATED_COLUMNS


def input_columns(claim_years: int = BULK_TEMPLATE_CLAIM_YEARS) -> list[str]:
    risk = [spec.name for spec in RISK_FIELDS]
    claims = [claim_column(year, name) for year in range(1, claim_years + 1) for name, _label, _kind in CLAIM_FIELDS]
    return risk + claims


def input_cells(inputs: WorkbookInputs, claim_years: int, *, percent_signs: bool) -> list[str]:
    """One policy as CSV cells in :func:`input_columns` order.

    Percentages are written as ``40%`` (``percent_signs``, for people editing the template) or as
    fractions such as ``0.4`` (for the results file). Both forms are read back the same way.
    """
    risk = inputs.risk_input
    cells: list[str] = []
    for spec in RISK_FIELDS:
        value = getattr(risk, spec.name)
        if spec.kind == "percent" and value is not None and not percent_signs:
            cells.append(input_value("money", value))
        else:
            text = input_value(spec.kind, value)
            cells.append(f"{text}%" if spec.kind == "percent" and text else text)
    for year in range(claim_years):
        claim = inputs.claims_history[year] if year < len(inputs.claims_history) else None
        for name, _label, kind in CLAIM_FIELDS:
            cells.append("" if claim is None else input_value(kind, getattr(claim, name)))
    return cells
