"""Reference (lookup) tables: the grey rating tables and yellow assumption tables of the workbook."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields, replace

TableKey = str | float | int


def normalise_key(key: object) -> object | None:
    """Normalise a lookup value the way Excel exact-match lookups compare values.

    Text is compared case-insensitively (as XLOOKUP/VLOOKUP do), numbers by value, and
    text never matches a number. Blank values never match anything.
    """
    if key is None or isinstance(key, bool):
        return None
    if isinstance(key, (int, float)):
        return float(key)
    if isinstance(key, str):
        text = key.strip()
        return text.casefold() if text else None
    return None


@dataclass(frozen=True, slots=True)
class TableRow:
    key: TableKey
    value: float
    description: str = ""


@dataclass(frozen=True, slots=True)
class RatingTable:
    """An Excel table (e.g. ``tblTradeRates``) supporting exact-match lookups."""

    name: str
    title: str
    key_label: str
    value_label: str
    rows: tuple[TableRow, ...]
    description_label: str | None = None
    column_order: tuple[str, ...] = ("key", "value", "description")

    def find(self, key: object) -> TableRow | None:
        target = normalise_key(key)
        if target is None:
            return None
        return next((row for row in self.rows if normalise_key(row.key) == target), None)

    def lookup(self, key: object) -> float | None:
        """Exact-match lookup returning the table value, or ``None`` (Excel ``#N/A``) if absent."""
        row = self.find(key)
        return None if row is None else row.value

    def contains(self, key: object) -> bool:
        return self.find(key) is not None

    @property
    def keys(self) -> tuple[TableKey, ...]:
        return tuple(row.key for row in self.rows)

    @property
    def columns(self) -> tuple[tuple[str, str], ...]:
        """Visible ``(field, label)`` pairs in worksheet column order."""
        labels = {"key": self.key_label, "value": self.value_label, "description": self.description_label}
        return tuple((name, labels[name]) for name in self.column_order if labels.get(name))

    def map_values(self, transform: Callable[[float], float]) -> RatingTable:
        return replace(self, rows=tuple(replace(row, value=transform(row.value)) for row in self.rows))


@dataclass(frozen=True, slots=True)
class ReferenceData:
    """All lookup tables used by the rater, in workbook sheet order."""

    trade_rates: RatingTable
    territory_factors: RatingTable
    limit_factors: RatingTable
    deductible_factors: RatingTable
    risk_factors: RatingTable
    inflation_rates: RatingTable
    development_factors: RatingTable

    @classmethod
    def table_names(cls) -> tuple[str, ...]:
        return tuple(field.name for field in fields(cls))

    def table(self, name: str) -> RatingTable:
        if name not in self.table_names():
            raise KeyError(f"Unknown reference table: {name}")
        return getattr(self, name)

    def as_dict(self) -> dict[str, RatingTable]:
        return {name: getattr(self, name) for name in self.table_names()}

    def with_inflation_shift(self, delta: float) -> ReferenceData:
        """Copy with every annual inflation assumption shifted by ``delta`` (0.02 = +2 points)."""
        return replace(self, inflation_rates=self.inflation_rates.map_values(lambda rate: rate + delta))
