"""Synthetic data loaders: reference tables and the default claims history (JSON files)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from rateriq.config import DATA_DIR
from rateriq.models.inputs import ClaimYear
from rateriq.models.reference import RatingTable, ReferenceData, TableRow

REFERENCE_TABLES_FILE = DATA_DIR / "reference_tables.json"
CLAIMS_HISTORY_FILE = DATA_DIR / "claims_history.json"


def _parse_table(spec: dict) -> RatingTable:
    rows = tuple(
        TableRow(key=row["key"], value=float(row["value"]), description=row.get("description", ""))
        for row in spec["rows"]
    )
    return RatingTable(
        name=spec["name"],
        title=spec["title"],
        key_label=spec["key_label"],
        value_label=spec["value_label"],
        rows=rows,
        description_label=spec.get("description_label"),
        column_order=tuple(spec.get("column_order", ("key", "value", "description"))),
    )


@lru_cache(maxsize=4)
def load_reference_data(path: Path = REFERENCE_TABLES_FILE) -> ReferenceData:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [name for name in ReferenceData.table_names() if name not in raw]
    if missing:
        raise ValueError(f"{path} is missing reference tables: {', '.join(missing)}")
    return ReferenceData(**{name: _parse_table(raw[name]) for name in ReferenceData.table_names()})


@lru_cache(maxsize=4)
def load_default_claims_history(path: Path = CLAIMS_HISTORY_FILE) -> tuple[ClaimYear, ...]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return tuple(ClaimYear.model_validate(row) for row in raw["claims"])


__all__ = ["load_default_claims_history", "load_reference_data"]
