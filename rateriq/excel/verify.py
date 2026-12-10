"""Verify a generated workbook: recalculate it in LibreOffice and compare every formula with Python.

Section 21 asks for every formula, worksheet reference, lookup range and dependency to be
validated before the workbook is delivered. Headless LibreOffice recalculates the workbook
from scratch, and each formula cell's result is compared with the value the Python rating
engine calculates for the same cell.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from rateriq.excel.writer import FormulaCell

if TYPE_CHECKING:
    from rateriq.excel.workbook import WorkbookBuild

# LibreOffice keeps cached results by default; OOXMLRecalcMode=0 forces a full recalculation on load.
_RECALCULATING_PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema"
           xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <item oor:path="/org.openoffice.Office.Calc/Formula/Load">
    <prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop>
  </item>
</oor:items>
"""


class LibreOfficeUnavailable(RuntimeError):
    """Raised when LibreOffice (soffice) is not installed."""


@dataclass(frozen=True, slots=True)
class Mismatch:
    sheet: str
    cell: str
    formula: str
    expected: object
    actual: object

    def __str__(self) -> str:
        return f"'{self.sheet}'!{self.cell}: expected {self.expected!r}, LibreOffice calculated {self.actual!r}"


@dataclass(frozen=True, slots=True)
class VerificationReport:
    checked: int
    mismatches: tuple[Mismatch, ...]

    @property
    def ok(self) -> bool:
        return not self.mismatches

    def summary(self, limit: int = 20) -> str:
        if self.ok:
            return f"Verified: all {self.checked} formula cells match the Python rating engine."
        lines = [f"{len(self.mismatches)} of {self.checked} formula cells differ from the Python rating engine:"]
        lines += [f"  {mismatch}" for mismatch in self.mismatches[:limit]]
        if len(self.mismatches) > limit:
            lines.append(f"  ... and {len(self.mismatches) - limit} more")
        return "\n".join(lines)


def find_soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def recalculate(workbooks: Sequence[Path], out_dir: Path) -> list[Path]:
    """Recalculate each workbook in headless LibreOffice and save the results to ``out_dir``."""
    soffice = find_soffice()
    if soffice is None:
        raise LibreOfficeUnavailable(
            "LibreOffice is not installed (e.g. `sudo apt-get install libreoffice-calc-nogui`)."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rateriq-lo-profile-") as profile:
        user_dir = Path(profile, "user")
        user_dir.mkdir()
        (user_dir / "registrymodifications.xcu").write_text(_RECALCULATING_PROFILE, encoding="utf-8")
        command = [
            soffice,
            f"-env:UserInstallation={Path(profile).as_uri()}",
            "--headless",
            "--norestore",
            "--calc",
            "--convert-to",
            "xlsx",
            "--outdir",
            str(out_dir),
            *(str(Path(path).resolve()) for path in workbooks),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False)
    outputs = [out_dir / Path(path).name for path in workbooks]
    if completed.returncode != 0 or not all(path.exists() for path in outputs):
        raise RuntimeError(f"LibreOffice recalculation failed: {completed.stderr or completed.stdout}")
    return outputs


def values_match(actual: object, expected: object) -> bool:
    """Compare a recalculated cell with the Python value (None means an Excel error is expected)."""
    if expected is None:
        return isinstance(actual, str) and actual.startswith("#")
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual == expected
    if isinstance(expected, date):
        actual_date = actual.date() if isinstance(actual, datetime) else actual
        return actual_date == (expected.date() if isinstance(expected, datetime) else expected)
    if isinstance(expected, (int, float)):
        return (
            isinstance(actual, (int, float))
            and not isinstance(actual, bool)
            and math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9)
        )
    return ("" if actual is None else actual) == expected


def compare(recalculated: Path, ledger: Sequence[FormulaCell]) -> VerificationReport:
    import warnings

    from openpyxl import load_workbook

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # openpyxl cannot read the data-bar extension
        workbook = load_workbook(recalculated, data_only=True)
    mismatches = []
    for cell in ledger:
        actual = workbook[cell.sheet][cell.cell].value
        if not values_match(actual, cell.expected):
            mismatches.append(Mismatch(cell.sheet, cell.cell, cell.formula, cell.expected, actual))
    return VerificationReport(checked=len(ledger), mismatches=tuple(mismatches))


def verify_builds(builds: Sequence[WorkbookBuild]) -> list[VerificationReport]:
    """Verify several workbooks with a single LibreOffice run (their file names must differ)."""
    with tempfile.TemporaryDirectory(prefix="rateriq-recalc-") as out_dir:
        recalculated = recalculate([build.path for build in builds], Path(out_dir))
        return [compare(path, build.ledger) for path, build in zip(recalculated, builds)]


def verify_workbook(build: WorkbookBuild) -> VerificationReport:
    return verify_builds([build])[0]
