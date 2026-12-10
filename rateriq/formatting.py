"""Excel-style display formatting shared by the engine commentary and the web templates.

``None`` represents an Excel error value (for example ``#N/A`` from a failed exact-match
lookup) and is always rendered as :data:`ERROR_TEXT`.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from rateriq.config import CURRENCY_SYMBOL

ERROR_TEXT = "#N/A"


def _fixed(value: float, decimals: int) -> str:
    # Round halves away from zero like Excel's FIXED()/ROUND() (Python's format() rounds half to even).
    rounded = Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    text = f"{abs(rounded):,.{decimals}f}"
    # Avoid "-£0" style output when a tiny negative rounds to zero.
    return ("-" if rounded < 0 else "") + text


def gbp(value: float | None, decimals: int = 0) -> str:
    if value is None:
        return ERROR_TEXT
    text = _fixed(value, decimals)
    return f"-{CURRENCY_SYMBOL}{text[1:]}" if text.startswith("-") else f"{CURRENCY_SYMBOL}{text}"


def signed_gbp(value: float | None, decimals: int = 0) -> str:
    if value is None:
        return ERROR_TEXT
    text = gbp(value, decimals)
    return text if text.startswith("-") or float(_fixed(value, decimals).replace(",", "")) == 0 else f"+{text}"


def pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return ERROR_TEXT
    return f"{_fixed(value * 100, decimals)}%"


def signed_pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return ERROR_TEXT
    text = pct(value, decimals)
    return text if text.startswith("-") or float(_fixed(value * 100, decimals).replace(",", "")) == 0 else f"+{text}"


def number(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return ERROR_TEXT
    return _fixed(value, decimals)


def integer(value: float | None) -> str:
    return number(value, 0)


def year(value: int | None) -> str:
    return ERROR_TEXT if value is None else str(int(value))


def uk_date(value: date | None) -> str:
    return "" if value is None else value.strftime("%d/%m/%Y")


def months(value: float | None) -> str:
    return ERROR_TEXT if value is None else f"{int(value)} months"


_FORMATTERS = {
    "gbp": lambda v: gbp(v, 0),
    "gbp2": lambda v: gbp(v, 2),
    "signed_gbp": lambda v: signed_gbp(v, 0),
    "pct": lambda v: pct(v, 1),
    "pct2": lambda v: pct(v, 2),
    "signed_pct": lambda v: signed_pct(v, 1),
    "factor": lambda v: number(v, 2),
    "rate": lambda v: number(v, 4),
    "decimal2": lambda v: number(v, 2),
    "integer": integer,
    "year": year,
    "date": uk_date,
    "months": months,
}


def format_value(value: Any, kind: str = "text") -> str:
    """Format ``value`` using a named Excel-like number format (``gbp``, ``pct``, ``factor``...)."""
    formatter = _FORMATTERS.get(kind)
    if formatter is not None:
        return formatter(value)
    return ERROR_TEXT if value is None else str(value)
