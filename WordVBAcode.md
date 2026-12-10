Option Explicit

Sub GenerateLiabilityRaterSpecification()

    Dim doc As Document
    Dim savePath As String

    Set doc = Documents.Add

    'Document formatting
    With doc.Styles(wdStyleNormal).Font
        .Name = "Aptos"
        .Size = 10
    End With

    With doc.PageSetup
        .TopMargin = InchesToPoints(0.75)
        .BottomMargin = InchesToPoints(0.75)
        .LeftMargin = InchesToPoints(0.8)
        .RightMargin = InchesToPoints(0.8)
    End With

    AddTitle doc, _
        "EXCEL LIABILITY INSURANCE RATER"

    AddParagraph doc, _
        "Complete Functional and Technical Build Specification"

    AddParagraph doc, _
        "Version 1.0 | Hackathon Demonstration"

    AddParagraph doc, _
        "Purpose: This document defines the requirements " & _
        "for generating a fully functional Excel-based " & _
        "Public Liability Insurance Pricing Rater."

    'SECTION 1
    AddHeading doc, "1. PROJECT OBJECTIVE"

    AddParagraph doc, _
        "Develop a professional Excel insurance pricing " & _
        "application containing interconnected rating " & _
        "tables, underwriting inputs, historical claims, " & _
        "claims adjustments, experience rating, book " & _
        "rating, technical premium calculations, scenario " & _
        "analysis and final quotation outputs."

    AddParagraph doc, _
        "The workbook must contain native Excel formulas " & _
        "and automatically recalculate when inputs change."

    AddParagraph doc, _
        "All rates and claims must be synthetic. The model " & _
        "is for demonstration purposes and must not be " & _
        "treated as an actuarially approved pricing tool."

    'SECTION 2
    AddHeading doc, "2. WORKBOOK ARCHITECTURE"

    AddParagraph doc, _
        "Create exactly 17 worksheets in this order:"

    AddBullet doc, "1. Instructions"
    AddBullet doc, "2. Dashboard"
    AddBullet doc, "3. Risk Input"
    AddBullet doc, "4. Trade Base Rates"
    AddBullet doc, "5. Territory Factors"
    AddBullet doc, "6. Limit Factors"
    AddBullet doc, "7. Deductible Factors"
    AddBullet doc, "8. Risk Factors"
    AddBullet doc, "9. Claims History"
    AddBullet doc, "10. Inflation Tables"
    AddBullet doc, "11. Development Factors"
    AddBullet doc, "12. Claims Adjustment"
    AddBullet doc, "13. Experience Rating"
    AddBullet doc, "14. Book Rating"
    AddBullet doc, "15. Pricing Engine"
    AddBullet doc, "16. Scenario Analysis"
    AddBullet doc, "17. Quote Summary"

    'SECTION 3
    AddHeading doc, "3. RISK INPUT SPECIFICATION"

    AddParagraph doc, _
        "Create a Risk Input worksheet using column A " & _
        "for field names and column B for input values."

    AddSpecification doc, "B5", _
        "Customer Name", "ABC Manufacturing Ltd"

    AddSpecification doc, "B6", _
        "Policy Reference", "PL-2027-001"

    AddSpecification doc, "B7", _
        "Business Type", "Manufacturing"

    AddSpecification doc, "B8", _
        "Trade Code", "T004"

    AddSpecification doc, "B9", _
        "Territory", "UK"

    AddSpecification doc, "B10", _
        "Business Type", "Renewal"

    AddSpecification doc, "B11", _
        "Policy Start Date", "01/01/2027"

    AddSpecification doc, "B12", _
        "Policy End Date", "31/12/2027"

    AddSpecification doc, "B15", _
        "Annual Turnover", "12000000"

    AddSpecification doc, "B16", _
        "Number of Employees", "250"

    AddSpecification doc, "B17", _
        "Annual Payroll", "8000000"

    AddSpecification doc, "B18", _
        "Number of Locations", "3"

    AddSpecification doc, "B21", _
        "Product", "Public Liability"

    AddSpecification doc, "B22", _
        "Limit of Indemnity", "5000000"

    AddSpecification doc, "B23", _
        "Deductible", "5000"

    AddSpecification doc, "B24", _
        "Coverage Territory", "UK"

    AddSpecification doc, "B27", _
        "Risk Quality", "Average"

    AddSpecification doc, "B28", _
        "Experience Credibility", "40%"

    AddSpecification doc, "B29", _
        "Book Credibility", "=1-B28"

    AddSpecification doc, "B30", _
        "Expense Ratio", "22%"

    AddSpecification doc, "B31", _
        "Target Profit Ratio", "10%"

    AddSpecification doc, "B32", _
        "Underwriter Adjustment", "0%"

    AddSpecification doc, "B33", _
        "Rating Year", "2027"

    AddParagraph doc, _
        "Editable input cells must be highlighted blue. " & _
        "Calculated cells must be highlighted green. " & _
        "Provide dropdown validation for trade code, " & _
        "territory, limit, deductible and risk quality."

    'SECTION 4
    AddHeading doc, "4. TRADE BASE RATING TABLE"

    AddParagraph doc, _
        "Create a table in Trade Base Rates beginning " & _
        "at cell A4. Columns: Trade Code, Industry, " & _
        "Base Rate per GBP 1,000 Turnover."

    AddRate doc, "T001", "Office Services", "0.80"
    AddRate doc, "T002", "Retail", "1.50"
    AddRate doc, "T003", "Hospitality", "2.40"
    AddRate doc, "T004", "Manufacturing", "3.20"
    AddRate doc, "T005", "Construction", "5.80"
    AddRate doc, "T006", "Logistics", "3.90"
    AddRate doc, "T007", "Food Processing", "3.50"
    AddRate doc, "T008", "Warehousing", "2.70"
    AddRate doc, "T009", "Healthcare Services", "4.20"
    AddRate doc, "T010", "Education", "1.80"
    AddRate doc, "T011", "Property Management", "2.60"
    AddRate doc, "T012", "Automotive Services", "4.10"
    AddRate doc, "T013", "Wholesale Distribution", "2.30"
    AddRate doc, "T014", "Engineering Services", "3.70"
    AddRate doc, "T015", "Cleaning Services", "3.10"

    AddParagraph doc, _
        "Excel table name: tblTradeRates."

    'SECTION 5
    AddHeading doc, "5. TERRITORY FACTORS"

    AddRate doc, "UK", "Reference Territory", "1.00"
    AddRate doc, "Ireland", "Ireland", "1.08"
    AddRate doc, "EU", "European Union", "1.12"
    AddRate doc, "Worldwide Ex US", _
        "Worldwide excluding USA", "1.30"
    AddRate doc, "Worldwide Incl US", _
        "Worldwide including USA", "1.75"

    AddParagraph doc, _
        "Store factors in columns A:B beginning at row 5. " & _
        "Use exact-match lookups. " & _
        "Excel table name: tblTerritoryFactors."

    'SECTION 6
    AddHeading doc, "6. LIMIT OF INDEMNITY FACTORS"

    AddRate doc, "1000000", "Limit", "0.78"
    AddRate doc, "2000000", "Limit", "0.90"
    AddRate doc, "5000000", "Limit", "1.00"
    AddRate doc, "10000000", "Limit", "1.23"
    AddRate doc, "15000000", "Limit", "1.38"
    AddRate doc, "20000000", "Limit", "1.55"

    AddParagraph doc, _
        "Store limits as numeric values in A5:B10. " & _
        "Excel table name: tblLimitFactors."

    'SECTION 7
    AddHeading doc, "7. DEDUCTIBLE FACTORS"

    AddRate doc, "0", "Deductible", "1.18"
    AddRate doc, "1000", "Deductible", "1.10"
    AddRate doc, "2500", "Deductible", "1.05"
    AddRate doc, "5000", "Deductible", "1.00"
    AddRate doc, "10000", "Deductible", "0.93"
    AddRate doc, "25000", "Deductible", "0.83"
    AddRate doc, "50000", "Deductible", "0.74"
    AddRate doc, "100000", "Deductible", "0.65"

    AddParagraph doc, _
        "Store values in A5:B12. " & _
        "Excel table name: tblDeductibleFactors."

    'SECTION 8
    AddHeading doc, "8. RISK MANAGEMENT FACTORS"

    AddRate doc, "Excellent", "Risk Quality", "0.80"
    AddRate doc, "Good", "Risk Quality", "0.90"
    AddRate doc, "Average", "Risk Quality", "1.00"
    AddRate doc, "Below Average", "Risk Quality", "1.15"
    AddRate doc, "Poor", "Risk Quality", "1.30"

    AddParagraph doc, _
        "Excel table name: tblRiskFactors."

    'SECTION 9
    AddHeading doc, "9. CLAIMS HISTORY"

    AddParagraph doc, _
        "Generate five years of synthetic claims data " & _
        "for policy years 2022 to 2026."

    AddParagraph doc, _
        "Required columns: Policy Year, Claim Count, " & _
        "Paid Claims, Outstanding Claims, Incurred Claims, " & _
        "Large Claims, Annual Turnover, Claim Frequency, " & _
        "Average Claim Cost."

    AddFormula doc, "Incurred Claims", _
        "=Paid Claims + Outstanding Claims"

    AddFormula doc, "Claim Frequency", _
        "=Claim Count / Annual Turnover * 1000000"

    AddFormula doc, "Average Claim Cost", _
        "=Incurred Claims / Claim Count"

    AddParagraph doc, _
        "Large claims must be a subset of incurred claims. " & _
        "They must not be added to incurred claims again."

    'SECTION 10
    AddHeading doc, "10. INFLATION TABLES"

    AddRate doc, "Attritional", "Annual Inflation", "4.0%"
    AddRate doc, "Large Claims", "Annual Inflation", "6.0%"
    AddRate doc, "Bodily Injury", "Annual Inflation", "7.0%"
    AddRate doc, "Property Damage", "Annual Inflation", "3.5%"

    AddFormula doc, "Inflated Attritional Claims", _
        "Attritional Claims * (1 + Inflation Rate) ^ Years"

    AddFormula doc, "Inflated Large Claims", _
        "Large Claims * (1 + Inflation Rate) ^ Years"

    AddParagraph doc, _
        "For the initial model, apply Attritional and " & _
        "Large Claims inflation only. The other assumptions " & _
        "are included for future extensions."

    'SECTION 11
    AddHeading doc, "11. DEVELOPMENT FACTORS"

    AddRate doc, "12 months", "Development", "1.40"
    AddRate doc, "24 months", "Development", "1.20"
    AddRate doc, "36 months", "Development", "1.10"
    AddRate doc, "48 months", "Development", "1.04"
    AddRate doc, "60 months", "Development", "1.00"

    AddParagraph doc, _
        "Use exact-match lookup based on claims " & _
        "development age in months."

    'SECTION 12
    AddHeading doc, "12. CLAIMS ADJUSTMENT"

    AddParagraph doc, _
        "Create the following columns:"

    AddBullet doc, "A: Policy Year"
    AddBullet doc, "B: Original Incurred Claims"
    AddBullet doc, "C: Large Claims"
    AddBullet doc, "D: Attritional Claims"
    AddBullet doc, "E: Years to Rating"
    AddBullet doc, "F: Attritional Inflation"
    AddBullet doc, "G: Large Claims Inflation"
    AddBullet doc, "H: Inflated Attritional Claims"
    AddBullet doc, "I: Inflated Large Claims"
    AddBullet doc, "J: Total Inflated Claims"
    AddBullet doc, "K: Development Age"
    AddBullet doc, "L: Development Factor"
    AddBullet doc, "M: Adjusted Ultimate Claims"
    AddBullet doc, "N: Historical Turnover"
    AddBullet doc, "O: Adjusted Loss Rate"

    AddFormula doc, "Adjusted Ultimate Claims", _
        "=Total Inflated Claims * Development Factor"

    AddFormula doc, "Adjusted Loss Rate", _
        "=Adjusted Ultimate Claims / Turnover * 1000"

    AddParagraph doc, _
        "Rows 5 to 9 contain policy years 2022 to 2026. " & _
        "Row 10 contains totals. The overall adjusted " & _
        "loss rate must be calculated using total claims " & _
        "divided by total historical turnover."

    'SECTION 13
    AddHeading doc, "13. EXPERIENCE RATING"

    AddFormula doc, "B5: Historical Incurred", _
        "='Claims Adjustment'!B10"

    AddFormula doc, "B6: Inflated Claims", _
        "='Claims Adjustment'!J10"

    AddFormula doc, "B7: Adjusted Ultimate Claims", _
        "='Claims Adjustment'!M10"

    AddFormula doc, "B8: Historical Turnover", _
        "='Claims Adjustment'!N10"

    AddFormula doc, "B9: Experience Loss Rate", _
        "=IFERROR(B7/B8*1000,0)"

    AddFormula doc, "B10: Current Turnover", _
        "='Risk Input'!B15"

    AddFormula doc, "B11: Experience Expected Claims", _
        "=B9*B10/1000"

    'SECTION 14
    AddHeading doc, "14. BOOK RATING"

    AddFormula doc, "B5: Trade Base Rate", _
        "Lookup from Trade Base Rates"

    AddFormula doc, "B6: Territory Factor", _
        "Lookup from Territory Factors"

    AddFormula doc, "B7: Limit Factor", _
        "Lookup from Limit Factors"

    AddFormula doc, "B8: Deductible Factor", _
        "Lookup from Deductible Factors"

    AddFormula doc, "B9: Risk Management Factor", _
        "Lookup from Risk Factors"

    AddFormula doc, "B11: Adjusted Book Rate", _
        "=PRODUCT(B5:B9)"

    AddFormula doc, "B12: Annual Turnover", _
        "='Risk Input'!B15"

    AddFormula doc, "B14: Book Expected Claims", _
        "=B11*B12/1000"

    'SECTION 15
    AddHeading doc, "15. PRICING ENGINE"

    AddFormula doc, "B5: Book Expected Claims", _
        "='Book Rating'!B14"

    AddFormula doc, "B6: Experience Expected Claims", _
        "='Experience Rating'!B11"

    AddFormula doc, "B8: Book Credibility", _
        "='Risk Input'!B29"

    AddFormula doc, "B9: Experience Credibility", _
        "='Risk Input'!B28"

    AddFormula doc, "B11: Blended Expected Claims", _
        "=B5*B8+B6*B9"

    AddFormula doc, "B13: Expense Ratio", _
        "='Risk Input'!B30"

    AddFormula doc, "B14: Profit Ratio", _
        "='Risk Input'!B31"

    AddFormula doc, "B16: Technical Premium", _
        "=IFERROR(B11/(1-B13-B14),0)"

    AddFormula doc, "B18: Underwriter Adjustment", _
        "='Risk Input'!B32"

    AddFormula doc, "B20: Final Quoted Premium", _
        "=B16*(1+B18)"

    AddFormula doc, "B22: Expected Loss Ratio", _
        "=IFERROR(B11/B20,0)"

    AddFormula doc, "B23: Premium Rate", _
        "=IFERROR(B20/'Risk Input'!B15*1000,0)"

    AddParagraph doc, _
        "The final quoted premium must only be " & _
        "presented as valid when all input validation " & _
        "checks pass."

    'SECTION 16
    AddHeading doc, "16. SCENARIO ANALYSIS"

    AddParagraph doc, _
        "Create eight independent what-if scenarios:"

    AddBullet doc, "Base Case"
    AddBullet doc, "Improved Risk Management"
    AddBullet doc, "Poor Risk Management"
    AddBullet doc, "Increased Deductible to GBP 25,000"
    AddBullet doc, "Reduced Deductible to GBP 1,000"
    AddBullet doc, "Higher Coverage Limit to GBP 10 million"
    AddBullet doc, "Adverse Claims Experience: +30%"
    AddBullet doc, "Higher Claims Inflation: +2 percentage points"

    AddParagraph doc, _
        "Each scenario must recalculate the relevant " & _
        "book or experience rating components rather " & _
        "than applying arbitrary adjustments to the " & _
        "final premium."

    AddParagraph doc, _
        "Display Book Claims, Experience Claims, " & _
        "Blended Claims, Technical Premium, Quoted Premium, " & _
        "Premium Difference and Percentage Difference."

    'SECTION 17
    AddHeading doc, "17. DASHBOARD"

    AddParagraph doc, _
        "Create a professional underwriting dashboard " & _
        "containing the following KPIs:"

    AddBullet doc, "Customer Name"
    AddBullet doc, "Annual Turnover"
    AddBullet doc, "Book Expected Claims Cost"
    AddBullet doc, "Experience Expected Claims Cost"
    AddBullet doc, "Blended Expected Claims Cost"
    AddBullet doc, "Technical Premium"
    AddBullet doc, "Final Quoted Premium"
    AddBullet doc, "Expected Loss Ratio"

    AddParagraph doc, _
        "Include four dynamic Excel charts:"

    AddBullet doc, "Book Rating vs Experience Rating"
    AddBullet doc, "Historical Claims Trend"
    AddBullet doc, "Scenario Premium Comparison"
    AddBullet doc, "Premium Component Breakdown"

    'SECTION 18
    AddHeading doc, "18. QUOTE SUMMARY"

    AddParagraph doc, _
        "Create a professional underwriting quotation " & _
        "containing customer information, policy details, " & _
        "coverage information, pricing results, " & _
        "credibility weighting and underwriting commentary."

    AddParagraph doc, _
        "All pricing values must link directly to the " & _
        "Pricing Engine. Do not independently calculate " & _
        "a second premium in Quote Summary."

    'SECTION 19
    AddHeading doc, "19. FORMATTING REQUIREMENTS"

    AddBullet doc, "Dark Navy: Worksheet Titles"
    AddBullet doc, "Light Blue: Editable Inputs"
    AddBullet doc, "Light Green: Calculated Values"
    AddBullet doc, "Light Grey: Reference Tables"
    AddBullet doc, "Yellow: Assumptions"
    AddBullet doc, "Red: Validation Errors"

    AddParagraph doc, _
        "Use Aptos or Calibri fonts. Apply currency, " & _
        "percentage and numeric formatting. Include " & _
        "borders, filters, freeze panes, dropdowns " & _
        "and conditional formatting."

    'SECTION 20
    AddHeading doc, "20. VALIDATION AND TESTING"

    AddBullet doc, _
        "Changing trade code must update the book premium."

    AddBullet doc, _
        "Increasing deductible must generally reduce " & _
        "the book-rated premium."

    AddBullet doc, _
        "Increasing coverage limit must generally " & _
        "increase the book-rated premium."

    AddBullet doc, _
        "Increasing historical claims must increase " & _
        "experience-rated expected claims."

    AddBullet doc, _
        "Changing credibility weights must change " & _
        "the blended expected claims."

    AddBullet doc, _
        "All scenario calculations must work independently."

    AddBullet doc, _
        "Dashboard and Quote Summary must match " & _
        "the Pricing Engine."

    AddBullet doc, _
        "Invalid inputs must prevent a quote from " & _
        "being marked valid."

    'SECTION 21
    AddHeading doc, "21. FINAL DEVELOPMENT INSTRUCTIONS"

    AddParagraph doc, _
        "Use this specification to generate a complete " & _
        "Microsoft Excel workbook named " & _
        "Advanced_Liability_Pricing_Rater.xlsx."

    AddParagraph doc, _
        "The workbook must contain exactly 17 worksheets, " & _
        "all required reference tables, synthetic claims, " & _
        "native Excel formulas, pricing calculations, " & _
        "scenario analysis, dashboard and quote summary."

    AddParagraph doc, _
        "All calculations must be dynamically connected. " & _
        "Do not hardcode final premiums."

    AddParagraph doc, _
        "Validate all formulas, worksheet references, " & _
        "lookup ranges and calculation dependencies " & _
        "before delivering the workbook."

    'Save document
    savePath = Environ("USERPROFILE") & _
        "\Documents\Liability_Rater_Build_Specification.docx"

    doc.SaveAs2 FileName:=savePath, _
        FileFormat:=wdFormatXMLDocument

    MsgBox "Specification document generated:" & _
        vbCrLf & savePath, vbInformation

End Sub


'------------------------------------------
' DOCUMENT FORMATTING HELPERS
'------------------------------------------

Sub AddTitle(doc As Document, txt As String)

    Dim p As Paragraph

    Set p = doc.Paragraphs.Add
    p.Range.Text = txt
    p.Range.Style = wdStyleTitle
    p.Range.InsertParagraphAfter

End Sub


Sub AddHeading(doc As Document, txt As String)

    Dim p As Paragraph

    Set p = doc.Paragraphs.Add
    p.Range.Text = txt
    p.Range.Style = wdStyleHeading1
    p.Range.InsertParagraphAfter

End Sub


Sub AddParagraph(doc As Document, txt As String)

    Dim p As Paragraph

    Set p = doc.Paragraphs.Add
    p.Range.Text = txt
    p.Range.InsertParagraphAfter

End Sub


Sub AddBullet(doc As Document, txt As String)

    Dim p As Paragraph

    Set p = doc.Paragraphs.Add
    p.Range.Text = txt
    p.Range.Style = wdStyleListBullet
    p.Range.InsertParagraphAfter

End Sub


Sub AddSpecification( _
    doc As Document, _
    cellRef As String, _
    fieldName As String, _
    defaultValue As String)

    AddParagraph doc, _
        cellRef & " | " & fieldName & _
        " | " & defaultValue

End Sub


Sub AddRate( _
    doc As Document, _
    code As String, _
    description As String, _
    rate As String)

    AddParagraph doc, _
        code & " | " & description & _
        " | " & rate

End Sub


Sub AddFormula( _
    doc As Document, _
    description As String, _
    formulaText As String)

    AddParagraph doc, _
        description & " : " & formulaText

End Sub
