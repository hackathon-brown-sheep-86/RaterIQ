# RaterIQ

RaterIQ is a Python web replica of the **Advanced Liability Pricing Rater**: the Excel Public Liability pricing workbook described in [WordVBAcode.md](WordVBAcode.md). The app keeps the workbook's 17 worksheets, its cell layout (for example `Book Rating!B14`) and its formulas. Each calculated cell shows its Excel formula, and the whole workbook recalculates whenever you change an input.

RaterIQ also generates the workbook itself: [Advanced_Liability_Pricing_Rater.xlsx](Advanced_Liability_Pricing_Rater.xlsx). It is a native Excel rater with the same data, logic and validation, and every formula in it is verified against the Python engine. See [Excel rater](#excel-rater).

> All rates and claims are synthetic. RaterIQ is for demonstration only and must not be treated as an actuarially approved pricing tool.

## Features

- **17 worksheets in the specification's order.** They appear as Excel-style tabs: Instructions, Dashboard, Risk Input, five rating tables, Claims History, Inflation Tables, Development Factors, Claims Adjustment, Experience Rating, Book Rating, Pricing Engine, Scenario Analysis and Quote Summary.
- **Live recalculation.** You edit the blue cells on Risk Input and Claims History. Each change is saved automatically and the calculated (green) cells refresh in place.
- **Book and experience rating with credibility blending.** Book claims use the trade rate and the territory, limit, deductible and risk factors. Experience claims are historical claims inflated and developed to the rating year. The engine blends the two, then loads the result for expenses, profit and the underwriter adjustment.
- **24 validation checks.** The quote is only marked **VALID** when every check passes. Failed lookups show as a red `#N/A` and flow through the calculations the way Excel errors do.
- **8 independent scenarios.** Each scenario changes one input and re-rates the book or experience components. It never adjusts the final premium directly.
- **Dashboard.** It shows the 8 KPIs and 4 Chart.js charts. The Quote Summary prints cleanly and every price on it is read from the Pricing Engine.
- **Bulk rating.** Upload a CSV of up to 1,000 policies and rate them all at once. You can step through each policy in the 17 worksheets, fix and re-rate it in place, see portfolio totals on the Dashboard, and download the results as CSV or Excel. See [Bulk rating](#bulk-rating).
- **JSON rating API.** Interactive documentation is served at `/docs`.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

python -m rateriq            # http://127.0.0.1:8000  (add --host 0.0.0.0 in containers, --reload for development)
python -m rateriq.excel      # write Advanced_Liability_Pricing_Rater.xlsx (add --verify to check it with LibreOffice)
pytest                       # run the test suite
```

The dashboard loads Chart.js from `cdn.jsdelivr.net`. Every other page works offline.

## Project structure

```
rateriq/
├── __main__.py            # `python -m rateriq` - starts uvicorn
├── config.py              # business-rule constants (products, underwriter band, claims lookback, sessions)
├── formatting.py          # Excel-style number formats shared by the engine and templates
├── data/                  # synthetic data + loaders
│   ├── reference_tables.json   # tblTradeRates, tblTerritoryFactors, ... tblDevelopmentFactors
│   ├── claims_history.json     # 2022-2026 claims for the demo case
│   ├── sample_bulk_policies.csv  # 20 synthetic policies for bulk rating
│   └── sample_bulk_policies_50.csv  # 50 policies with deliberate mistakes, for testing an upload by hand
├── models/
│   ├── inputs.py          # RiskInput (Risk Input sheet), ClaimYear, WorkbookInputs - Pydantic
│   ├── reference.py       # RatingTable (exact-match lookups), ReferenceData
│   └── results.py         # one dataclass per calculation sheet, plus validation and scenarios
├── engine/                # one module per calculation worksheet
│   ├── formulas.py        # Excel semantics: None = #N/A, add/mul/div/iferror
│   ├── claims.py          # 9.  Claims History derived columns
│   ├── adjustment.py      # 12. Claims Adjustment (inflation + development)
│   ├── experience.py      # 13. Experience Rating
│   ├── book.py            # 14. Book Rating
│   ├── pricing.py         # 15. Pricing Engine
│   ├── validation.py      # validation checks -> quote status
│   ├── scenarios.py       # 16. Scenario Analysis
│   ├── commentary.py      # Quote Summary underwriting commentary
│   ├── rating.py          # core chain: claims -> adjustment -> experience/book -> pricing
│   └── workbook.py        # rate_workbook(): core chain + scenarios + commentary
├── excel/                 # the .xlsx rater, generated with XlsxWriter
│   ├── workbook.py        # build_workbook(): writes the 17 worksheets
│   ├── sheets/            # one builder per worksheet (reference tables share one)
│   ├── layout.py          # cell map shared between worksheets (Risk Input rows, Pricing Engine cells, ...)
│   ├── expressions.py     # Excel formula builders (lookups, Excel-style text formatting)
│   ├── writer.py          # writes each formula with the Python engine's value for it
│   ├── styles.py          # Section 19 colour scheme and number formats
│   └── verify.py          # recalculates in LibreOffice and compares every formula with Python
├── bulk/                  # bulk CSV rating; usable from a script without the web server
│   ├── columns.py         # CSV layout: Risk Input columns + claims_N_* groups, header aliases
│   ├── parser.py          # reads a CSV into WorkbookInputs, reporting problems by row and column
│   ├── batch.py           # an uploaded batch: policies as uploaded and as edited
│   ├── rating.py          # rates each policy (cached) and totals the portfolio over valid quotes
│   └── export.py          # CSV template, results CSV and results Excel workbook
└── web/                   # FastAPI + Jinja2
    ├── app.py             # create_app() factory
    ├── sheets.py          # the 17-worksheet registry
    ├── session.py         # per-browser state: your quote, the bulk batch and the open policy (in memory)
    ├── forms.py           # Risk Input / Claims History form layout and parsing
    ├── presenters.py      # sheet view models, the workbook's formulas, chart data
    ├── routes/pages.py    # HTML worksheets (GET) and editable sheets (POST)
    ├── routes/bulk.py     # Bulk Rating page: upload, policy navigator, downloads
    ├── routes/api.py      # JSON API
    ├── templates/         # base layout, partials and one template per worksheet type
    └── static/            # CSS colour scheme, autosave / filter / sort JS, dashboard charts
tests/                     # engine golden values, Section 20 requirements, web + API, Excel workbook, bulk rating
```

The engine has no dependency on the web layer. You can call `rateriq.engine.rate_workbook(WorkbookInputs(...))` from a notebook, a batch job or another API.

## Rating method

| Step | Formula |
|---|---|
| Incurred claims | Paid + Outstanding (large claims are a subset and are never added again) |
| Inflated claims | Attritional × (1 + 4%)^years + Large × (1 + 6%)^years, where years = Rating Year − Policy Year |
| Adjusted ultimate claims | Inflated claims × development factor (exact match on age in months) |
| Experience loss rate | Σ adjusted ultimate ÷ Σ historical turnover × 1,000 |
| Book rate | Trade base rate × territory × limit × deductible × risk factors |
| Expected claims | Rate × current turnover ÷ 1,000, for both book and experience |
| Blended claims | Book × book credibility + Experience × experience credibility |
| Technical premium | Blended ÷ (1 − expense ratio − profit ratio) |
| Final quoted premium | Technical × (1 + underwriter adjustment) |

The demo case is ABC Manufacturing Ltd (T004, £12m turnover, UK, £5m limit, £5k deductible). It rates as follows:

- Book claims: £38,400
- Experience claims: £43,515.36
- Blended claims: £40,446.14
- Technical and final quoted premium: **£59,479.62**
- Expected loss ratio: 68.0%

## JSON API

```bash
# Rate the demo case with overrides. Omitted fields use the demo values; percentages are fractions.
curl -s -X POST http://127.0.0.1:8000/api/rate \
  -H 'content-type: application/json' \
  -d '{"risk_input": {"trade_code": "T005", "deductible": 25000, "experience_credibility": 0.5}}'
```

| Endpoint | Purpose |
|---|---|
| `POST /api/rate` | Returns the full calculated workbook: every sheet, validation, scenarios and commentary |
| `GET /api/defaults` | Returns the demo-case inputs; you can post this back to `/api/rate` |
| `GET /api/reference-data` | Returns all rating and assumption tables |
| `GET /api/health` | Liveness check |

## Bulk rating

The **Bulk rating** button in the header opens a page where you upload a CSV with one policy per row. Every row is rated with the same engine, the same 24 validation checks and the same 8 scenarios as a single quote. The results appear in the workbook's existing structure:

- **Results table.** The Bulk Rating page lists every policy with its premium, loss ratio, quote status and failed checks, and you can filter and sort it. Rows that couldn't be read are listed separately, with their row number and the reason.
- **Policy navigator.** **Open** (or **Fix**, for an invalid quote) loads a policy into the 17 worksheets. A bar under the tabs shows *Policy N of M* with ◀ ▶ buttons and a box for the policy number. You can stay on one sheet, for example Book Rating, and step through every policy in the batch.
- **Editing.** While a batch policy is open, changes on Risk Input and Claims History are saved to that policy in the batch. The results, portfolio and downloads update, and the policy is marked *Edited*. **Revert policy** in the header restores the uploaded values, and **Revert all edits** on the Bulk Rating page restores every policy. **Exit to my quote** goes back to your own quote, which bulk rating never changes.
- **Portfolio Dashboard.** While a batch is loaded, the Dashboard has a switch between the open quote and the *Portfolio* view. The Portfolio view shows the same 8 KPIs and 4 charts, totalled across the batch's valid quotes, plus premium by trade and the number of policies failing each validation check. Invalid quotes are left out of the totals because their premium can't be offered.
- **Downloads.**
  - *Results CSV* has every rated policy's inputs, as uploaded or edited, followed by its key results. You can edit it and upload it again: the result columns are ignored.
  - *Results Excel* has three sheets. *Bulk Results* is a filterable table with a totals row. *Portfolio* has KPI formulas over the valid quotes and a premium-by-trade chart. *Not Rated* lists the rows that couldn't be read.

**CSV layout**

Download the CSV template from the Bulk Rating page. It holds the demo case as an example row. The columns are:

- **Risk Input.** All 22 Risk Input fields, with the names the JSON API uses: `customer_name`, `policy_reference`, `business_type`, `trade_code`, … `rating_year`. Every column is required. A blank cell is rated as a blank input, so it fails the relevant validation check.
- **Claims history.** One group of six columns per claims year: `claims_1_policy_year`, `claims_1_claim_count`, `claims_1_paid_claims`, `claims_1_outstanding_claims`, `claims_1_large_claims` and `claims_1_annual_turnover`, then `claims_2_…` and so on. The template has five groups and up to ten are accepted. Leave a whole group blank for a policy with fewer years of history.

Values are read as follows:

- **Headers** match regardless of case, spaces and punctuation, so `Annual Turnover` works as well as `annual_turnover`. Short forms such as `claims_1_paid` and `y1_paid` also work. Unrecognised columns are ignored with a warning.
- **Percentages** can be written as `22%` or as the fraction `0.22`. A number without `%` is a fraction, as in Excel and the JSON API. So `22` means 2,200%, which fails validation rather than being silently misread.
- **Dates** can be written as `2027-01-01` or as `01/01/2027` (day first).
- **Amounts** may include `£` and thousands separators, and use a full stop for decimals. A decimal comma, as in `1234,56`, is reported as unreadable rather than read as 123,456. Within a claims year, a blank amount counts as 0.
- **Files.** Excel's CSV UTF-8, CSV (comma delimited) and Unicode Text formats are all read, and semicolon or tab delimiters are detected. Each upload can hold up to 1,000 policies and 5 MB.
- **Unreadable rows.** A row with an unreadable value, such as text in a number column, is not rated. It is reported with its spreadsheet row number (the header is row 1) and the column's name as written in the file. Every other row is rated.

**Sample file**

**Try the sample now** loads [sample_bulk_policies.csv](rateriq/data/sample_bulk_policies.csv). It holds 20 synthetic policies, PL-2027-101 to PL-2027-120, covering all 15 trades, new business and renewals, and every coverage territory. 18 of them rate as valid quotes, with a total final premium of £1,681,281. The other two contain deliberate mistakes, so you can try the fix-and-re-rate workflow:

- **PL-2027-119 (Corvid Engineering)** has trade code `T016`, which isn't in `tblTradeRates`. Change it to `T014` (Engineering Services) on Risk Input.
- **PL-2027-120 (Bluebell Events)** has 2025 large claims of £81,500, more than that year's incurred claims of £25,800. It is a typo for £18,500; correct it on Claims History.

**50-policy test file.** **Download 50-policy test file** on the Bulk Rating page saves [sample_bulk_policies_50.csv](rateriq/data/sample_bulk_policies_50.csv), for trying an upload by hand. It holds 50 synthetic policies, PL-2027-201 to PL-2027-250, covering every trade, limit, coverage territory and risk quality. They have 2 to 5 claims years, with some large claims and claim-free years, and one account is claim-free throughout. A few rows use the alternative formats (`dd/mm/yyyy` dates, `£` amounts with commas, percentages as fractions), which are read the same way as the template's. On upload, 48 rows are rated: 42 valid quotes totalling £6,582,950, and 6 invalid ones. Two rows can't be read. Each of these eight rows has one deliberate mistake:

| Policy | Mistake | Fix |
|---|---|---|
| PL-2027-207 | Trade code `T80` | `T008` (Warehousing), on Risk Input |
| PL-2027-213 | Expense ratio `25` without `%`, read as 2,500% | 25%, on Risk Input |
| PL-2027-222 | Policy end date 31/05/2026, before the start date | 31/05/2028, on Risk Input |
| PL-2027-226 | Customer name left blank | Elmstead Home Care Ltd, on Risk Input |
| PL-2027-231 | Underwriter adjustment 65%, outside ±50% | 6.5%, on Risk Input |
| PL-2027-238 | 2024 large claims £420,000, more than that year's incurred claims | £42,000, on Claims History |
| PL-2027-217 (row 18) | Start date 31/04/2027 doesn't exist, so the row isn't rated | 30/04/2027 in the CSV, then upload again |
| PL-2027-244 (row 45) | Annual turnover `TBC`, so the row isn't rated | 32700000 in the CSV, then upload again |

After the six fixes in RaterIQ, all 48 rated policies are valid quotes, totalling £7,222,602.

Like single quotes, batches are held per browser session in server memory and are lost when the server restarts. Browser tabs in the same session share the batch and the open policy, but each page saves to the quote or policy it shows. A page left open in another tab therefore never changes a different policy. If a page's batch has since been replaced or cleared, its changes are refused with a notice to reload. The server keeps batches for the 50 most recently active sessions (`SESSION_MAX_BATCHES` in `config.py`).

## Excel rater

[Advanced_Liability_Pricing_Rater.xlsx](Advanced_Liability_Pricing_Rater.xlsx) is the workbook the specification asks for. It is generated from the same rating tables, claims history and logic as the web rater. Open it in Excel 2010 or later (including Microsoft 365) or in LibreOffice; it contains no macros.

**What's inside**

- **Worksheets and tables.** The workbook has the 17 worksheets in the specification's order. The rating tables are named Excel tables starting at A4: `tblTradeRates`, `tblTerritoryFactors`, `tblLimitFactors`, `tblDeductibleFactors` and `tblRiskFactors`. Two more tables, `tblInflationRates` and `tblDevelopmentFactors`, hold the assumptions.
- **Formulas.** Every calculation is a native formula, and inputs sit in the specification's cells, so you can change any blue cell and the whole workbook recalculates. Lookups use exact-match `INDEX`/`MATCH` with structured references. A blank or unknown key gives `#N/A`, and the error carries through to the quote exactly as in the Python rater.
- **Dropdowns and validation.** Trade code, territories, limit, deductible, risk quality, business type and product have dropdowns. Numbers and dates have range checks. The 24 validation checks sit on Risk Input next to the inputs, and an input turns red when its check fails. `Pricing Engine!B25` shows **VALID** only when all 24 checks pass.
- **Scenario Analysis.** Each of the eight scenarios gets its own row of drivers (risk quality, limit, deductible, claims loading, inflation shift) and is re-rated from the rating tables and adjusted claims. The scenario drivers are yellow assumption cells you can change, and the scenario names follow them.
- **Dashboard and Quote Summary.** The Dashboard has the 8 KPIs and four charts that update with the data. Scenario bars are coloured by whether the premium rises or falls, and the premium breakdown is a waterfall. The Quote Summary links every price to the Pricing Engine and builds the underwriting commentary with formulas.
- **Formatting.** Cells follow the Section 19 colours. Number formats are set throughout, and the workbook has filters, frozen panes and conditional formatting. Input and assumption cells are unlocked, so protecting a sheet leaves only them editable.

**Regenerating and verifying**

```bash
python -m rateriq.excel                     # writes ./Advanced_Liability_Pricing_Rater.xlsx (demo case)
python -m rateriq.excel --inputs risk.json  # pre-fill a different risk (same JSON shape as GET /api/defaults)
python -m rateriq.excel --verify            # also recalculate with LibreOffice and check every formula
```

Each formula cell is written together with the value the Python engine calculates for it. As a result the file displays correct values even in viewers that don't recalculate, and Excel recalculates everything when it opens the file. `--verify` uses headless LibreOffice (`sudo apt-get install libreoffice-calc-nogui`) to recalculate every formula from scratch and compares each one, about 640 cells, with the Python engine.

The test suite runs this comparison for valid quotes, failed lookups, blank inputs, claims edge cases and a three-year claims history. It also changes inputs inside a generated workbook and checks the recalculated premium. These LibreOffice tests are skipped when `soffice` isn't installed.

## Interpretation notes

The specification leaves a few points open. RaterIQ resolves them as follows:

- **Territory factor.** The factor is driven by **B24 Coverage Territory**, because the table includes coverage scopes such as "Worldwide Incl US". **B9 Territory** records the insured's home territory and is validated but does not affect the price.
- **B10.** The spec labels both B7 and B10 as "Business Type". B10 holds New Business / Renewal, so it is labelled *Business Type (New / Renewal)*.
- **Development age.** Age = (Rating Year − Policy Year) × 12, capped at the oldest age in the table (60 months, fully developed). The exact-match lookup therefore always finds a factor for mature years.
- **Scenarios.**
  - *Improved Risk Management* moves risk quality one grade better, e.g. Average → Good.
  - *Poor Risk Management* sets risk quality to Poor.
  - *Adverse Claims +30%* scales paid, outstanding and large claims. Claim counts are unchanged.
  - *Higher Inflation* adds 2 points to every inflation assumption.
- **Validation.**
  - The underwriter adjustment must lie within ±50%. This is configurable in `config.py`.
  - Policy start and end dates must be in order, and the policy must start in the rating year.
  - The rating year must follow every claims year, and every claims year must fall within the 10 years before it (`CLAIMS_LOOKBACK_YEARS`).
  - Large claims may not exceed incurred claims. The comparison is made to the penny.
- **Input limits.** Some values are rejected outright with HTTP 422 and are never saved:
  - years outside 1900–2100
  - amounts above £1 trillion
  - counts above 10 million
  - percentages beyond ±10,000%

  These limits exist only to catch typos and keep the calculations from crashing. Realistic ranges are enforced by the validation checks.
- **Error handling.**
  - Expense and profit ratios that total 100% or more produce a technical premium of £0 rather than a negative one. The quote is invalid in that case. The Pricing Engine therefore uses `=IF(ROUND(B13+B14,9)<1,IFERROR(B11/(1-B13-B14),0),0)` in place of the specification's plain `IFERROR` formula. The sum is rounded first so that floating-point noise cannot make 22.4% + 77.6% count as just under 100%.
  - Claim frequency and average cost show 0 for a claim-free year instead of `#DIV/0!`.
- **Rounding.** Amounts and percentages in text round halves away from zero, as Excel does: £7,500.50 shows as £7,501.
- **Excel compatibility.** The workbook uses `INDEX`/`MATCH` rather than `XLOOKUP` so that it works in every Excel version since 2010 and in LibreOffice. Text lookups escape Excel's wildcards (`*`, `?`, `~`), so codes match literally, as they do in the Python rater. The workbook needs at least one claims year; `python -m rateriq.excel` rejects an empty claims history.
- **State.** Inputs are stored per browser session in server memory and reset when the server restarts. **Reset inputs** in the header restores the demo case; while a bulk policy is open, the same button reads **Revert policy**. Reference data is edited in `rateriq/data/reference_tables.json`. Run `python -m rateriq.excel` afterwards to refresh the Excel rater.