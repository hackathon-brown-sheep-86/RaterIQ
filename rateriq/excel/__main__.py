"""``python -m rateriq.excel`` - write (and optionally verify) the Excel rater."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rateriq.excel.verify import LibreOfficeUnavailable, verify_workbook
from rateriq.excel.workbook import DEFAULT_FILENAME, build_workbook
from rateriq.models import WorkbookInputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rateriq-excel", description="Generate the Advanced Liability Pricing Rater Excel workbook."
    )
    parser.add_argument("-o", "--output", type=Path, default=Path(DEFAULT_FILENAME), help="Workbook path to write.")
    parser.add_argument(
        "--inputs",
        type=Path,
        help="JSON file of workbook inputs (same shape as GET /api/defaults); defaults to the demo case.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Recalculate the workbook with LibreOffice and check every formula against the Python engine.",
    )
    args = parser.parse_args(argv)

    inputs = WorkbookInputs()
    try:
        if args.inputs:
            inputs = WorkbookInputs.model_validate(json.loads(args.inputs.read_text(encoding="utf-8")))
        build = build_workbook(args.output, inputs)
    except (OSError, ValueError) as exc:  # unreadable file, invalid JSON/inputs, unsupported claims history
        print(f"Cannot build the workbook: {exc}", file=sys.stderr)
        return 2
    pricing = build.result.pricing
    print(
        f"Wrote {build.path} - {len(build.ledger)} formula cells; final quoted premium "
        f"£{pricing.final_quoted_premium:,.2f} ({pricing.quote_status})."
    )
    if not args.verify:
        return 0
    try:
        report = verify_workbook(build)
    except LibreOfficeUnavailable as exc:
        print(f"Cannot verify: {exc}", file=sys.stderr)
        return 2
    print(report.summary())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
