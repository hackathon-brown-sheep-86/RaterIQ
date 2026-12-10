"""Builders for Excel formula text (US-English syntax, comma separators, no leading "=").

The ``*_text`` helpers render numbers as text exactly like :mod:`rateriq.formatting`, so the
commentary and messages built inside the workbook read the same as in the web rater.
FIXED() is used instead of TEXT() because TEXT format codes are not portable across locales.
"""

from __future__ import annotations

from collections.abc import Iterable


def quote_sheet(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def ref(sheet: str, cell: str) -> str:
    return f"{quote_sheet(sheet)}!{cell}"


def literal(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def column(table: str, header: str) -> str:
    """Structured reference to a whole table column, e.g. ``tblTradeRates[Trade Code]``."""
    escaped = "".join("'" + char if char in "[]#'" else char for char in header)
    return f"{table}[{escaped}]"


def exact_text(key: str) -> str:
    """A text key for MATCH(..., 0) with Excel's wildcards (* ? ~) escaped, so matching is literal like Python."""
    return f'SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM({key}),"~","~~"),"*","~*"),"?","~?")'


def lookup_text(key: str, table: str, key_header: str, value_header: str) -> str:
    """Exact-match lookup on a text key; case-insensitive, wildcard-free and blank-safe (blank -> #N/A)."""
    return f"INDEX({column(table, value_header)},MATCH({exact_text(key)},{column(table, key_header)},0))"


def lookup_number(key: str, table: str, key_header: str, value_header: str) -> str:
    """Exact-match lookup on a numeric key. A blank key is #N/A rather than a match on 0."""
    return (
        f"IF(ISBLANK({key}),NA(),INDEX({column(table, value_header)},"
        f"MATCH({key},{column(table, key_header)},0)))"
    )


def gbp_text(expr: str, decimals: int = 0) -> str:
    return f'IF(ROUND({expr},{decimals})<0,"-£"&FIXED(-({expr}),{decimals}),"£"&FIXED({expr},{decimals}))'


def pct_text(expr: str, decimals: int = 1) -> str:
    return f'FIXED(({expr})*100,{decimals})&"%"'


def signed_pct_text(expr: str, decimals: int = 1) -> str:
    return f'IF(ROUND(({expr})*100,{decimals})>0,"+","")&{pct_text(expr, decimals)}'


def number_text(expr: str, decimals: int) -> str:
    return f"FIXED({expr},{decimals})"


def date_text(expr: str) -> str:
    """dd/mm/yyyy without TEXT(), which would depend on the user's locale."""
    return f'RIGHT("0"&DAY({expr}),2)&"/"&RIGHT("0"&MONTH({expr}),2)&"/"&YEAR({expr})'


def display_text(expr: str) -> str:
    """A cell value as the validation messages show it: 7500 -> "7,500", 7500.5 -> "7,500.5", text trimmed."""
    whole = f"FIXED(TRUNC({expr}),0)"
    fraction = f'MID(ROUND(ABS({expr}-TRUNC({expr})),10)&"",2,99)'
    return f"IF(ISNUMBER({expr}),{whole}&{fraction},TRIM({expr}))"


def or_na(text_expr: str) -> str:
    """Show "#N/A" as text where the Python rater would print an error value."""
    return f'IFERROR({text_expr},"#N/A")'


def join(items: Iterable[tuple[str, str]], separator: str = ", ") -> str:
    """Join the texts whose condition is true - TEXTJOIN-style but compatible with Excel 2010."""
    body = "&".join(f'IF({condition},{literal(separator)}&{text},"")' for condition, text in items)
    return f"MID({body},{len(separator) + 1},32767)"


def status(condition: str) -> str:
    """PASS/FAIL for a validation check; any error in the test counts as a FAIL."""
    return f'IFERROR(IF({condition},"PASS","FAIL"),"FAIL")'
