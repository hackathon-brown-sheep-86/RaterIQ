"""Excel rater: an .xlsx replica of the Python rater with native, dynamically connected formulas.

``build_workbook()`` writes the workbook; ``verify_workbook()`` recalculates it in LibreOffice and
checks every formula cell against the Python rating engine.
"""

from rateriq.excel.verify import VerificationReport, verify_workbook
from rateriq.excel.workbook import DEFAULT_FILENAME, WorkbookBuild, build_workbook

__all__ = ["DEFAULT_FILENAME", "VerificationReport", "WorkbookBuild", "build_workbook", "verify_workbook"]
