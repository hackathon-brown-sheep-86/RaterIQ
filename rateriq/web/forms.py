"""HTML form definitions for the editable worksheets and conversion to/from the input models.

The Risk Input layout mirrors the specification: column A labels, column B values, with
section headings in the spare rows (4, 14, 20 and 26). Percentages are typed as percent
values (40 = 40%) and stored as fractions, as Excel does.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from pydantic import ValidationError

from rateriq.config import SUPPORTED_PRODUCTS, TRANSACTION_TYPES
from rateriq.formatting import gbp
from rateriq.models import ClaimYear, ReferenceData, RiskInput, TableRow, normalise_key

TEXT_KINDS = frozenset({"text", "choice"})
CHOICE_KINDS = frozenset({"choice", "money_choice"})


@dataclass(frozen=True, slots=True)
class FieldSpec:
    row: int
    name: str
    label: str
    kind: str  # text | choice | money_choice | date | money | integer | percent | year | calculated
    options: str | None = None  # reference table name, "transaction_types" or "products"
    note: str = ""


@dataclass(frozen=True, slots=True)
class FieldSection:
    row: int
    title: str
    fields: tuple[FieldSpec, ...]


RISK_INPUT_SECTIONS: tuple[FieldSection, ...] = (
    FieldSection(4, "Customer & Policy", (
        FieldSpec(5, "customer_name", "Customer Name", "text"),
        FieldSpec(6, "policy_reference", "Policy Reference", "text"),
        FieldSpec(7, "business_type", "Business Type", "text", note="Industry description"),
        FieldSpec(8, "trade_code", "Trade Code", "choice", "trade_rates"),
        FieldSpec(9, "territory", "Territory", "choice", "territory_factors",
                  note="Insured's home territory (informational)"),
        FieldSpec(10, "transaction_type", "Business Type (New / Renewal)", "choice", "transaction_types"),
        FieldSpec(11, "policy_start_date", "Policy Start Date", "date"),
        FieldSpec(12, "policy_end_date", "Policy End Date", "date"),
    )),
    FieldSection(14, "Exposure", (
        FieldSpec(15, "annual_turnover", "Annual Turnover", "money", note="Exposure base for book and experience rating"),
        FieldSpec(16, "number_of_employees", "Number of Employees", "integer"),
        FieldSpec(17, "annual_payroll", "Annual Payroll", "money"),
        FieldSpec(18, "number_of_locations", "Number of Locations", "integer"),
    )),
    FieldSection(20, "Coverage", (
        FieldSpec(21, "product", "Product", "choice", "products"),
        FieldSpec(22, "limit_of_indemnity", "Limit of Indemnity", "money_choice", "limit_factors"),
        FieldSpec(23, "deductible", "Deductible", "money_choice", "deductible_factors"),
        FieldSpec(24, "coverage_territory", "Coverage Territory", "choice", "territory_factors"),
    )),
    FieldSection(26, "Rating Parameters", (
        FieldSpec(27, "risk_quality", "Risk Quality", "choice", "risk_factors"),
        FieldSpec(28, "experience_credibility", "Experience Credibility", "percent",
                  note="Weight given to the claims experience"),
        FieldSpec(29, "book_credibility", "Book Credibility", "calculated", note="=1-B28"),
        FieldSpec(30, "expense_ratio", "Expense Ratio", "percent"),
        FieldSpec(31, "target_profit_ratio", "Target Profit Ratio", "percent"),
        FieldSpec(32, "underwriter_adjustment", "Underwriter Adjustment", "percent",
                  note="Loading (+) or discount (-) on the technical premium"),
        FieldSpec(33, "rating_year", "Rating Year", "year", note="Historical claims are trended to this year"),
    )),
)

# Claims History input columns: (field, label, kind, worksheet column letter).
CLAIM_INPUT_COLUMNS: tuple[tuple[str, str, str, str], ...] = (
    ("policy_year", "Policy Year", "year", "A"),
    ("claim_count", "Claim Count", "integer", "B"),
    ("paid_claims", "Paid Claims", "money", "C"),
    ("outstanding_claims", "Outstanding Claims", "money", "D"),
    ("large_claims", "Large Claims", "money", "F"),
    ("annual_turnover", "Annual Turnover", "money", "G"),
)
_CLAIM_FIELD = re.compile(r"claims-(\d{1,2})-([a-z_]+)")


def iter_input_fields() -> Iterator[FieldSpec]:
    for section in RISK_INPUT_SECTIONS:
        for spec in section.fields:
            if spec.kind != "calculated":
                yield spec


# --------------------------------------------------------------------------- rendering


@dataclass(frozen=True, slots=True)
class Option:
    value: str
    label: str
    selected: bool = False
    invalid: bool = False


def _plain_number(value: float) -> str:
    text = f"{round(value, 6):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def input_value(kind: str, value: object) -> str:
    """Render a stored value as an HTML input value (dates ISO, percentages as percent)."""
    if value is None:
        return ""
    if kind == "date" and isinstance(value, date):
        return value.isoformat()
    if kind == "percent":
        return _plain_number(float(value) * 100)
    if kind in {"money", "money_choice", "integer", "year"}:
        return _plain_number(float(value))
    return str(value)


def risk_input_values(risk: RiskInput) -> dict[str, str]:
    return {spec.name: input_value(spec.kind, getattr(risk, spec.name)) for spec in iter_input_fields()}


def _option_label(table_name: str, row: TableRow) -> str:
    if table_name == "trade_rates":
        return f"{row.key} – {row.description}"
    if table_name in {"limit_factors", "deductible_factors"}:
        return gbp(float(row.key))
    return str(row.key)


def field_options(spec: FieldSpec, current: object, reference: ReferenceData) -> list[Option]:
    if spec.options == "transaction_types":
        choices = [(value, value) for value in TRANSACTION_TYPES]
    elif spec.options == "products":
        choices = [(value, value) for value in SUPPORTED_PRODUCTS]
    else:
        table_name = spec.options or ""
        choices = [(row.key, _option_label(table_name, row)) for row in reference.table(table_name).rows]
    target = normalise_key(current)
    options = [
        Option(value=input_value(spec.kind, key), label=label, selected=target is not None and normalise_key(key) == target)
        for key, label in choices
    ]
    if not any(option.selected for option in options):
        if target is None:
            options.insert(0, Option(value="", label="— Select —", selected=True, invalid=True))
        else:
            current_text = input_value(spec.kind, current)
            options.insert(0, Option(value=current_text, label=f"{current_text} (not in table)", selected=True, invalid=True))
    return options


def risk_input_options(risk: RiskInput, reference: ReferenceData) -> dict[str, list[Option]]:
    return {
        spec.name: field_options(spec, getattr(risk, spec.name), reference)
        for spec in iter_input_fields()
        if spec.kind in CHOICE_KINDS
    }


def claims_input_values(claims: Sequence[ClaimYear]) -> list[dict[str, str]]:
    return [
        {name: input_value(kind, getattr(claim, name)) for name, _label, kind, _column in CLAIM_INPUT_COLUMNS}
        for claim in claims
    ]


# --------------------------------------------------------------------------- parsing


class FormValueError(ValueError):
    """A submitted value could not be converted to the field's type."""


_NUMBER_NOISE = str.maketrans("", "", "£,% _")


def _to_float(text: str) -> float:
    try:
        value = float(text.translate(_NUMBER_NOISE))
    except ValueError:
        raise FormValueError("must be a number") from None
    if not math.isfinite(value):
        raise FormValueError("must be a finite number")
    return value


def _to_int(text: str) -> int:
    value = _to_float(text)
    if not value.is_integer():
        raise FormValueError("must be a whole number")
    return int(value)


def _to_date(text: str) -> date:
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise FormValueError("must be a date (dd/mm/yyyy)")


def convert(kind: str, raw: object) -> object:
    """Convert one submitted form value; blank numeric/date cells become ``None``.

    ``percent`` values are typed as percentages (22 = 22%); ``decimal`` values are plain numbers
    (0.22 stays 0.22), the form the bulk CSV uses for percentages without a % sign.
    """
    text = str(raw if raw is not None else "").strip()
    if kind in TEXT_KINDS:
        return text
    if not text:
        return None
    if kind in {"money", "money_choice", "decimal"}:
        return _to_float(text)
    if kind in {"integer", "year"}:
        return _to_int(text)
    if kind == "percent":
        return _to_float(text) / 100
    if kind == "date":
        return _to_date(text)
    raise ValueError(f"Unknown field kind: {kind}")


def _model_errors(error: ValidationError, labels: Mapping[str, str], prefix: str = "") -> dict[str, str]:
    messages: dict[str, str] = {}
    for item in error.errors():
        field = str(item["loc"][0]) if item["loc"] else "input"
        messages[prefix + field] = f"{prefix}{labels.get(field, field)}: {item['msg']}."
    return messages


def parse_risk_input(form: Mapping[str, object]) -> tuple[RiskInput | None, dict[str, str]]:
    values: dict[str, object] = {}
    errors: dict[str, str] = {}
    for spec in iter_input_fields():
        try:
            values[spec.name] = convert(spec.kind, form.get(spec.name))
        except FormValueError as exc:
            errors[spec.name] = f"{spec.label} {exc}."
    if errors:
        return None, errors
    try:
        return RiskInput.model_validate(values), {}
    except ValidationError as exc:
        return None, _model_errors(exc, {spec.name: spec.label for spec in iter_input_fields()})


def parse_claims_history(form: Mapping[str, object]) -> tuple[tuple[ClaimYear, ...] | None, dict[str, str]]:
    indexes = sorted({int(match.group(1)) for key in form.keys() if (match := _CLAIM_FIELD.fullmatch(key))})
    if not indexes:
        return None, {"claims": "No claims history rows were submitted."}
    claims: list[ClaimYear] = []
    errors: dict[str, str] = {}
    for index in indexes:
        values: dict[str, object] = {}
        for name, label, kind, _column in CLAIM_INPUT_COLUMNS:
            key = f"claims-{index}-{name}"
            try:
                value = convert(kind, form.get(key))
            except FormValueError as exc:
                errors[key] = f"Row {index + 5} {label} {exc}."
                continue
            # A blank amount behaves like an empty Excel cell (zero); a blank year stays blank.
            values[name] = value if value is not None or name == "policy_year" else 0
        if errors:
            continue
        try:
            claims.append(ClaimYear.model_validate(values))
        except ValidationError as exc:
            labels = {name: label for name, label, _kind, _column in CLAIM_INPUT_COLUMNS}
            errors.update(_model_errors(exc, labels, prefix=f"Row {index + 5} "))
    if errors:
        return None, errors
    return tuple(claims), {}
