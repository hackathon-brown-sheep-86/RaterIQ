"""Cell formats implementing the specification's colour scheme (Section 19).

Dark navy titles, light blue editable inputs, light green calculated values, light grey
reference tables, yellow assumptions and red validation errors - the same palette as the
web rater's stylesheet.
"""

from __future__ import annotations

from xlsxwriter.format import Format
from xlsxwriter.workbook import Workbook

FONT = "Calibri"
FONT_SIZE = 10

NAVY = "#1F2A44"
NAVY_700 = "#263A63"
NAVY_500 = "#2F5597"
INK = "#1E293B"
MUTED = "#5B6474"
GRID = "#D5DBE5"
SECTION_BG = "#F6F8FC"
INPUT_BG, INPUT_BORDER = "#DDEBF7", "#8DB4E2"
CALC_BG, CALC_BORDER = "#E2EFDA", "#A9D08E"
REF_BG, REF_BORDER = "#EDEDED", "#BFBFBF"
ASSUME_BG, ASSUME_BORDER = "#FFF2CC", "#FFD966"
ERROR_BG, ERROR_INK = "#FFC7CE", "#9C0006"
OK_BG, OK_INK = "#C6EFCE", "#006100"
APPLIED_BG, ACCENT = "#FDE7D7", "#C55A11"
CHART_BLUE, CHART_LIGHT_BLUE, CHART_GREEN = "#5B9BD5", "#9DC3E6", "#70AD47"
CHART_ORANGE, CHART_GREY, CHART_RED = "#C55A11", "#A5A5A5", "#C00000"

TAB_COLOURS = {
    "guide": "#7F7F7F",
    "output": NAVY,
    "input": CHART_BLUE,
    "reference": CHART_GREY,
    "assumption": "#FFC000",
    "calculation": CHART_GREEN,
}

NUM_FORMATS = {
    "gbp": '"£"#,##0;-"£"#,##0',
    "gbp2": '"£"#,##0.00;-"£"#,##0.00',
    "gbp3": '"£"#,##0.000',
    "signed_gbp": '+"£"#,##0;-"£"#,##0;"£"0',
    "pct": "0.0%",
    "pct0": "0%",
    "signed_pct": "+0.0%;-0.0%;0.0%",
    "factor": "0.00",
    "decimal2": "0.00",
    "rate": "0.0000",
    "integer": "#,##0",
    "year": "0",
    "date": "dd/mm/yyyy",
    "months": '0 "months"',
}

_BOX = {"border": 1}

ROLES: dict[str, dict[str, object]] = {
    "plain": {},
    "label": {**_BOX, "border_color": GRID},
    "input": {**_BOX, "bg_color": INPUT_BG, "border_color": INPUT_BORDER, "locked": False},
    "calc": {**_BOX, "bg_color": CALC_BG, "border_color": CALC_BORDER},
    "ref": {**_BOX, "bg_color": REF_BG, "border_color": REF_BORDER},
    "assume": {**_BOX, "bg_color": ASSUME_BG, "border_color": ASSUME_BORDER, "locked": False},
    "header": {
        **_BOX,
        "bold": True,
        "font_color": "#FFFFFF",
        "bg_color": NAVY_700,
        "border_color": NAVY_700,
        "text_wrap": True,
        "valign": "vcenter",
    },
    "section": {
        "bold": True,
        "font_size": 9,
        "font_color": NAVY,
        "bg_color": SECTION_BG,
        "bottom": 1,
        "bottom_color": GRID,
        "valign": "vcenter",
    },
    "title": {"bold": True, "font_size": 18, "font_color": "#FFFFFF", "bg_color": NAVY, "valign": "vcenter", "indent": 1},
    "subtitle": {"italic": True, "font_color": "#D9E1F2", "bg_color": NAVY_700, "valign": "vcenter", "indent": 1},
    "note": {"italic": True, "font_color": MUTED, "text_wrap": True, "valign": "top"},
    "formula": {"font_name": "Consolas", "font_size": 9, "font_color": "#334155", "valign": "vcenter"},
    "link": {"font_color": NAVY_500, "underline": 1},
}


class Styles:
    """Creates and caches XlsxWriter formats from a role, a number format and overrides."""

    def __init__(self, workbook: Workbook) -> None:
        self._workbook = workbook
        self._cache: dict[tuple[tuple[str, object], ...], Format] = {}
        self._conditional: dict[str, Format] = {}

    def conditional(self, name: str) -> Format:
        """Formats for conditional formatting (only the properties that change)."""
        if name not in self._conditional:
            props = {
                "error": {"bg_color": ERROR_BG, "font_color": ERROR_INK, "bold": True},
                "ok": {"bg_color": OK_BG, "font_color": OK_INK, "bold": True},
                "applied": {"bg_color": APPLIED_BG, "font_color": ACCENT, "bold": True},
                "up": {"font_color": CHART_RED},
                "down": {"font_color": OK_INK},
            }[name]
            self._conditional[name] = self._workbook.add_format(props)
        return self._conditional[name]

    def get(self, **props: object) -> Format:
        props.setdefault("font_name", FONT)
        props.setdefault("font_size", FONT_SIZE)
        props.setdefault("valign", "vcenter")
        key = tuple(sorted(props.items()))
        if key not in self._cache:
            self._cache[key] = self._workbook.add_format(props)
        return self._cache[key]

    def __call__(self, role: str = "plain", kind: str | None = None, **extra: object) -> Format:
        props = dict(ROLES[role])
        if kind is not None and kind in NUM_FORMATS:
            props["num_format"] = NUM_FORMATS[kind]
        props.update(extra)
        return self.get(**props)
