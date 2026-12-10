"""Domain models: workbook inputs, reference tables and calculated results."""

from rateriq.models.inputs import ClaimYear, RiskInput, WorkbookInputs
from rateriq.models.reference import RatingTable, ReferenceData, TableRow, normalise_key
from rateriq.models.results import (
    BookRatingResult,
    ClaimsAdjustmentResult,
    ClaimsAdjustmentRow,
    ClaimsAdjustmentTotals,
    ClaimsHistoryResult,
    ClaimsHistoryRow,
    ExperienceRatingResult,
    PricingResult,
    RatingResult,
    ScenarioResult,
    ValidationCheck,
    ValidationReport,
)

__all__ = [
    "BookRatingResult",
    "ClaimYear",
    "ClaimsAdjustmentResult",
    "ClaimsAdjustmentRow",
    "ClaimsAdjustmentTotals",
    "ClaimsHistoryResult",
    "ClaimsHistoryRow",
    "ExperienceRatingResult",
    "PricingResult",
    "RatingResult",
    "RatingTable",
    "ReferenceData",
    "RiskInput",
    "ScenarioResult",
    "TableRow",
    "ValidationCheck",
    "ValidationReport",
    "WorkbookInputs",
    "normalise_key",
]
