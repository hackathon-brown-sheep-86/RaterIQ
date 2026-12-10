"""Jinja2 environment with Excel-style formatting filters and workbook-wide globals."""

from __future__ import annotations

from pathlib import Path

from starlette.templating import Jinja2Templates

from rateriq import __version__
from rateriq.config import APP_NAME, WORKBOOK_NAME, WORKBOOK_TITLE
from rateriq.formatting import format_value
from rateriq.web.sheets import KIND_LABELS, SHEETS

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

LEGEND_LABELS = {
    "title": "Dark navy · worksheet titles",
    "input": "Light blue · editable inputs",
    "calc": "Light green · calculated values",
    "ref": "Light grey · reference tables",
    "assume": "Yellow · assumptions",
    "error": "Red · validation errors",
}

templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.filters["fmt"] = format_value
templates.env.globals.update(
    app_name=APP_NAME,
    workbook_name=WORKBOOK_NAME,
    workbook_title=WORKBOOK_TITLE,
    version=__version__,
    sheets=SHEETS,
    kind_labels=KIND_LABELS,
    legend_labels=LEGEND_LABELS,
)
