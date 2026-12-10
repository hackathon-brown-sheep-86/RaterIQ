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
│   └── claims_history.json     # 2022-2026 claims for the demo case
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
└── web/                   # FastAPI + Jinja2
    ├── app.py             # create_app() factory
    ├── sheets.py          # the 17-worksheet registry
    ├── session.py         # per-browser workbook state (in memory, cookie-based)
    ├── forms.py           # Risk Input / Claims History form layout and parsing
    ├── presenters.py      # sheet view models, the workbook's formulas, chart data
    ├── routes/pages.py    # HTML worksheets (GET) and editable sheets (POST)
    ├── routes/api.py      # JSON API
    ├── templates/         # base layout, partials and one template per worksheet type
    └── static/            # CSS colour scheme, autosave / filter / sort JS, dashboard charts
tests/                     # engine golden values, Section 20 requirements, web + API, Excel workbook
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
- **State.** Inputs are stored per browser session in server memory and reset when the server restarts. **Reset inputs** in the header restores the demo case. Reference data is edited in `rateriq/data/reference_tables.json`. Run `python -m rateriq.excel` afterwards to refresh the Excel rater.