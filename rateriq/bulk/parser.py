"""Read a bulk CSV of policies into workbook inputs, reporting problems row by row.

Problems with the file as a whole (wrong format, missing columns, too many rows) raise
:class:`BulkFileError`. A row with an unreadable value is reported and left out; every other
row becomes a :class:`ParsedPolicy` and is rated, with the usual validation checks deciding
whether its quote is valid. Messages quote the header text exactly as it appears in the file.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from rateriq.bulk.columns import CLAIM_FIELDS, RISK_FIELDS, Column, classify, claim_column, is_calculated
from rateriq.config import BULK_MAX_CLAIM_YEARS, BULK_MAX_FILE_BYTES, BULK_MAX_POLICIES
from rateriq.models import ClaimYear, RiskInput, WorkbookInputs
from rateriq.web.forms import FormValueError, convert

_DELIMITERS = (",", ";", "\t")
_SHOWN_VALUE_LENGTH = 40
_NUMBER_KINDS = frozenset({"money", "money_choice", "integer", "year", "percent", "decimal"})
_THOUSANDS = re.compile(r"[-+]?\s*£?\s*[-+]?\d{1,3}(?:,\d{3})+(?:\.\d*)?\s*%?")


class BulkFileError(ValueError):
    """The uploaded file as a whole cannot be used."""

    def __init__(self, *messages: str) -> None:
        super().__init__(" ".join(messages))
        self.messages = tuple(messages)


@dataclass(frozen=True, slots=True)
class ParsedPolicy:
    row: int  # spreadsheet row number in the file (the header is row 1)
    inputs: WorkbookInputs


@dataclass(frozen=True, slots=True)
class RowError:
    row: int
    reference: str  # policy reference (or customer name) when readable, to help find the row
    messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ParsedFile:
    policies: tuple[ParsedPolicy, ...]
    rejected: tuple[RowError, ...]
    warnings: tuple[str, ...]


def decode(data: bytes) -> str:
    """Decode CSV bytes saved by Excel or another tool (UTF-8, UTF-16 or Windows-1252)."""
    if data.startswith(b"PK\x03\x04"):
        raise BulkFileError("This looks like an Excel workbook. Save it as CSV (comma delimited) and upload the CSV.")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            raise BulkFileError("The file could not be read as UTF-16 (Unicode) text.") from None
    if b"\x00" in data[:4096]:
        raise BulkFileError("This is not a text CSV file.")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _delimiter(text: str) -> str:
    """The delimiter that splits the header line into the most columns (comma, semicolon or tab)."""
    header = next((line for line in text.splitlines() if line.strip()), "")
    return max(_DELIMITERS, key=header.count)


def _shown(raw: str) -> str:
    raw = raw.strip()
    return raw if len(raw) <= _SHOWN_VALUE_LENGTH else raw[: _SHOWN_VALUE_LENGTH - 1] + "…"


def _cell_value(kind: str, raw: str) -> object:
    # A percentage written without a % sign is a fraction (0.22 = 22%), as in Excel and the JSON API.
    # Writing 22 for 22% therefore reads as 2,200%, which the validation checks reject.
    if kind == "percent" and "%" not in raw:
        kind = "decimal"
    if kind in _NUMBER_KINDS and "," in raw and not _THOUSANDS.fullmatch(raw.strip()):
        # Commas may only group thousands: a decimal comma (1234,56) would otherwise read as 123456.
        raise FormValueError("must use a full stop for decimals; commas may only separate thousands")
    return convert(kind, raw)


def _model_errors(error: ValidationError, names: Mapping[str, str]) -> list[str]:
    messages = []
    for item in error.errors():
        field = str(item["loc"][0]) if item["loc"] else ""
        messages.append(f"{names.get(field, field or 'Row')}: {item['msg']}.")
    return messages


class _Layout:
    """Where each input column sits in the file, and the header text the file uses for it."""

    def __init__(self, header: Sequence[str]) -> None:
        self.index: dict[Column, int] = {}
        self.names: dict[Column, str] = {}
        errors: list[str] = []
        unknown: list[str] = []
        for position, raw in enumerate(header):
            text = raw.strip()
            if not text or is_calculated(text):
                continue
            column = classify(text)
            if column is None:
                unknown.append(text)
            elif column in self.index:
                errors.append(f"Column '{text}' appears more than once (also as '{self.names[column]}').")
            elif column.year is not None and column.year > BULK_MAX_CLAIM_YEARS:
                errors.append(f"Column '{text}': at most {BULK_MAX_CLAIM_YEARS} claims years are supported.")
            else:
                self.index[column] = position
                self.names[column] = text

        missing = [spec.name for spec in RISK_FIELDS if Column(spec.name) not in self.index]
        if missing:
            errors.append(f"Missing columns: {', '.join(missing)}. Download the CSV template for the expected layout.")
        self.years = sorted({column.year for column in self.index if column.year is not None})
        if not self.years:
            first = ", ".join(claim_column(1, name) for name, _label, _kind in CLAIM_FIELDS)
            errors.append(f"No claims-history columns found - each policy needs at least {first}.")
        for year in self.years:
            absent = [claim_column(year, name) for name, _l, _k in CLAIM_FIELDS if Column(name, year) not in self.index]
            if absent:
                errors.append(f"Claims year {year} is missing columns: {', '.join(absent)}.")
        if errors:
            raise BulkFileError(*errors)
        self.warnings = [f"Ignored unrecognised columns: {', '.join(unknown)}."] if unknown else []

    def cell(self, cells: Sequence[str], column: Column) -> str:
        position = self.index[column]
        return cells[position] if position < len(cells) else ""

    def name(self, column: Column) -> str:
        return self.names[column]


def _parse_row(layout: _Layout, cells: Sequence[str]) -> tuple[WorkbookInputs | None, list[str]]:
    messages: list[str] = []
    values: dict[str, object] = {}
    names: dict[str, str] = {}
    for spec in RISK_FIELDS:
        column = Column(spec.name)
        raw = layout.cell(cells, column)
        names[spec.name] = layout.name(column)
        try:
            values[spec.name] = _cell_value(spec.kind, raw)
        except FormValueError as exc:
            messages.append(f"{layout.name(column)} {exc} (found '{_shown(raw)}').")
    risk = None
    if not messages:
        try:
            risk = RiskInput.model_validate(values)
        except ValidationError as exc:
            messages.extend(_model_errors(exc, names))

    claims: list[ClaimYear] = []
    for year in layout.years:
        raws = {name: layout.cell(cells, Column(name, year)) for name, _label, _kind in CLAIM_FIELDS}
        if not any(raw.strip() for raw in raws.values()):
            continue  # an empty claims year: the policy has fewer years of history
        claim_values: dict[str, object] = {}
        claim_names: dict[str, str] = {}
        failed = False
        for name, _label, kind in CLAIM_FIELDS:
            column = Column(name, year)
            claim_names[name] = layout.name(column)
            try:
                value = _cell_value(kind, raws[name])
            except FormValueError as exc:
                messages.append(f"{layout.name(column)} {exc} (found '{_shown(raws[name])}').")
                failed = True
                continue
            # A blank amount is an empty cell (zero), as on the Claims History sheet; a blank year stays blank.
            claim_values[name] = value if value is not None or name == "policy_year" else 0
        if failed:
            continue
        try:
            claims.append(ClaimYear.model_validate(claim_values))
        except ValidationError as exc:
            messages.extend(_model_errors(exc, claim_names))

    if messages or risk is None:
        return None, messages
    return WorkbookInputs(risk_input=risk, claims_history=tuple(claims)), []


def parse_policies_csv(data: bytes, *, max_policies: int = BULK_MAX_POLICIES) -> ParsedFile:
    """Parse a bulk CSV (one row per policy) into workbook inputs."""
    if len(data) > BULK_MAX_FILE_BYTES:
        raise BulkFileError(f"The file is larger than the {BULK_MAX_FILE_BYTES // (1024 * 1024)} MB limit.")
    text = decode(data)
    if not text.strip():
        raise BulkFileError("The file is empty.")
    try:
        records = list(csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text)))
    except csv.Error as exc:
        raise BulkFileError(f"The file could not be read as CSV: {exc}.") from None

    numbered = [(number, cells) for number, cells in enumerate(records, start=1) if any(c.strip() for c in cells)]
    if not numbered:
        raise BulkFileError("The file is empty.")
    (_header_row, header), rows = numbered[0], numbered[1:]
    layout = _Layout(header)
    if not rows:
        raise BulkFileError("The file has a header row but no policies.")
    if len(rows) > max_policies:
        raise BulkFileError(
            f"The file has {len(rows):,} policies; the limit is {max_policies:,} per upload. Split it into smaller files."
        )

    policies: list[ParsedPolicy] = []
    rejected: list[RowError] = []
    width = len(header)
    reference_column, customer_column = Column("policy_reference"), Column("customer_name")
    for number, cells in rows:
        inputs, messages = _parse_row(layout, cells)
        if len(cells) > width and any(cell.strip() for cell in cells[width:]):
            messages.append(f"The row has {len(cells)} values but the header has {width} columns.")
            inputs = None
        if inputs is None:
            reference = layout.cell(cells, reference_column).strip() or layout.cell(cells, customer_column).strip()
            rejected.append(RowError(number, _shown(reference), tuple(messages)))
        else:
            policies.append(ParsedPolicy(number, inputs))

    warnings = list(layout.warnings)
    rows_by_reference: dict[str, list[int]] = defaultdict(list)
    for policy in policies:
        reference = policy.inputs.risk_input.policy_reference
        if reference:
            rows_by_reference[reference].append(policy.row)
    duplicates = [f"{ref} (rows {', '.join(map(str, numbers))})" for ref, numbers in rows_by_reference.items() if len(numbers) > 1]
    if duplicates:
        warnings.append(f"Policy references used more than once: {'; '.join(duplicates[:5])}{' …' if len(duplicates) > 5 else ''}.")
    return ParsedFile(tuple(policies), tuple(rejected), tuple(warnings))
