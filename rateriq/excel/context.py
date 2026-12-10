"""Shared state for the worksheet builders: workbook, formats, inputs and the Python results."""

from __future__ import annotations

from dataclasses import dataclass, field

from xlsxwriter.workbook import Workbook

from rateriq.engine import SCENARIOS, rate
from rateriq.engine.scenarios import ScenarioCase, ScenarioDefinition
from rateriq.excel.styles import Styles
from rateriq.excel.writer import FormulaCell, SheetWriter
from rateriq.models import RatingResult, ReferenceData, ScenarioResult, WorkbookInputs
from rateriq.web.sheets import Sheet


@dataclass(frozen=True, slots=True)
class ScenarioRun:
    definition: ScenarioDefinition
    case: ScenarioCase
    result: RatingResult  # the scenario's complete re-rating
    summary: ScenarioResult  # its row on Scenario Analysis


@dataclass
class BuildContext:
    workbook: Workbook
    styles: Styles
    inputs: WorkbookInputs
    reference: ReferenceData
    result: RatingResult
    runs: tuple[ScenarioRun, ...]
    ledger: list[FormulaCell] = field(default_factory=list)

    @property
    def claims_count(self) -> int:
        return len(self.inputs.claims_history)

    def add_sheet(self, sheet: Sheet) -> SheetWriter:
        return SheetWriter(self.workbook.add_worksheet(sheet.title), sheet, self.styles, self.ledger)


def scenario_runs(inputs: WorkbookInputs, reference: ReferenceData, result: RatingResult) -> tuple[ScenarioRun, ...]:
    summaries = {summary.key: summary for summary in result.scenarios}
    runs = []
    for definition in SCENARIOS:
        case = definition.build(inputs, reference)
        runs.append(ScenarioRun(definition, case, rate(case.inputs, case.reference), summaries[definition.key]))
    return tuple(runs)
