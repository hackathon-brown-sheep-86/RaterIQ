"""Arithmetic helpers with Excel error semantics.

``None`` plays the role of an Excel error value (``#N/A``, ``#DIV/0!``): it propagates
through arithmetic until caught by :func:`iferror`, so engine code reads like the
worksheet formulas in the specification.
"""

from __future__ import annotations

import math

Value = float | None


def add(*values: Value) -> Value:
    """``=SUM(...)`` - returns ``None`` if any operand is an error."""
    if any(value is None for value in values):
        return None
    return float(sum(values))


def mul(*values: Value) -> Value:
    """``=PRODUCT(...)`` - returns ``None`` if any operand is an error."""
    if any(value is None for value in values):
        return None
    return float(math.prod(values))


def div(numerator: Value, denominator: Value) -> Value:
    """``=numerator/denominator`` - ``None`` for errors and division by zero (``#DIV/0!``)."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def compound(amount: Value, rate: Value, years: Value) -> Value:
    """``=amount*(1+rate)^years`` - ``None`` (Excel ``#NUM!``) if the result overflows."""
    if amount is None or rate is None or years is None:
        return None
    try:
        result = amount * (1 + rate) ** years
    except OverflowError:
        return None
    return result if math.isfinite(result) else None


def loadings_below_100_percent(expense_ratio: float, profit_ratio: float) -> bool:
    """``=ROUND(expense+profit,9)<1`` - rounding stops float noise counting 100% as just below it."""
    return round(expense_ratio + profit_ratio, 9) < 1


def iferror(value: Value, fallback: float = 0.0) -> float:
    """``=IFERROR(value, fallback)``."""
    return fallback if value is None else value
