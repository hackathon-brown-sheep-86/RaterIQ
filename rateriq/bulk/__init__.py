"""Bulk rating: rate a CSV of policies, browse them in the worksheets and download the results.

* :mod:`.columns` - the CSV layout (Risk Input columns + claims-year column groups)
* :mod:`.parser`  - read an uploaded CSV into workbook inputs, with row-level errors
* :mod:`.batch`   - the uploaded batch, as uploaded and as edited in the worksheets
* :mod:`.rating`  - per-policy results (cached) and portfolio totals
* :mod:`.export`  - CSV template, results CSV and results Excel workbook
"""

from rateriq.bulk.batch import Batch, BatchPolicy
from rateriq.bulk.parser import BulkFileError, ParsedFile, RowError, parse_policies_csv
from rateriq.bulk.rating import PolicyRow, Portfolio, build_portfolio, policy_rows

__all__ = [
    "Batch",
    "BatchPolicy",
    "BulkFileError",
    "ParsedFile",
    "PolicyRow",
    "Portfolio",
    "RowError",
    "build_portfolio",
    "parse_policies_csv",
    "policy_rows",
]
