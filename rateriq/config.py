"""Application settings and business-rule constants."""

from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"

APP_NAME = "RaterIQ"
WORKBOOK_NAME = "Advanced_Liability_Pricing_Rater"
WORKBOOK_TITLE = "Advanced Liability Pricing Rater"
CURRENCY_SYMBOL = "£"

# Risk Input dropdown values that are not driven by a reference table.
SUPPORTED_PRODUCTS: tuple[str, ...] = ("Public Liability",)
TRANSACTION_TYPES: tuple[str, ...] = ("New Business", "Renewal")

# Underwriter discretion band (Risk Input!B32). Outside this range the quote is invalid.
UNDERWRITER_ADJUSTMENT_MIN = -0.50
UNDERWRITER_ADJUSTMENT_MAX = 0.50

# Claims history must fall within this many years before the rating year (catches year typos).
CLAIMS_LOOKBACK_YEARS = 10

# Monetary comparisons ignore floating-point noise below half a penny.
MONEY_TOLERANCE = 0.005

# Inflation table keys applied in the initial model (Section 10).
ATTRITIONAL_INFLATION_KEY = "Attritional"
LARGE_CLAIMS_INFLATION_KEY = "Large Claims"

# Web session store.
SESSION_COOKIE_NAME = "rateriq_session"
SESSION_MAX_ENTRIES = 1000
SESSION_COOKIE_MAX_AGE = 60 * 60 * 24 * 7
# Sessions that may hold an uploaded bulk batch at once; the least recently used batch is dropped first.
SESSION_MAX_BATCHES = 50

# Bulk rating (CSV upload): one row per policy with Risk Input columns and claims-year column groups.
BULK_MAX_POLICIES = 1000
BULK_MAX_FILE_BYTES = 5 * 1024 * 1024
BULK_MAX_CLAIM_YEARS = 10
BULK_TEMPLATE_CLAIM_YEARS = 5
