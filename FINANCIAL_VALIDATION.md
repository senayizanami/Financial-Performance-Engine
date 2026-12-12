# Phase 3 financial validation report

Validated on 11 December 2026 using the local synthetic dataset.

## Input and coverage

- Processed 159,934 actual lines and 22,656 plan rows, split equally between Budget and Rolling Forecast. The reporting layer retains 79,967 actual P&L lines and all plan rows.
- FY2022–FY2025 contain all 12 reporting months for each company and scenario. The 276 actual lines in fiscal periods 13–16 all post in December, including 138 P&L lines. Reporting assigns them to December while preserving the original fiscal period.
- The raw-file check matched every classic FI posting to the Universal Journal, including the signed amounts. All 79,967 documents balanced exactly. Debit is positive and credit is negative in HSL. Revenue signs are reversed for management reporting. Expenses retain their source signs, including 672 negative P&L expense lines.
- All 1,344 lines with a reversal reference had a unique earlier line with the opposite local amount when matched by company, referenced document, and line item. Of these, 76 crossed a fiscal year boundary. Both sides remain in their posting periods.
- Plans are unique per company, fiscal year, month, version, cost center, profit center, and GL account. Both versions have the same 11,328 monthly cells as the P&L actuals after the December mapping. All plan amounts are positive in this extract. The engine retains explicit zero values and flags unmatched cells separately.
- Actual transaction currencies and plan currencies agree with company master data in this extract. P&L cost centers, groups, profit centers, and GL accounts map to their dimensions. Posted and assigned profit centers agree. Five balance sheet accounts are excluded. GL master data classifies revenue as credit-normal and expenses as debit-normal. The two revenue accounts are classified separately as product and service revenue.

## FY2025 results by company and scenario

Monetary amounts are in millions of the currency shown on each row.

| Company | Currency | Scenario | Revenue | Gross profit | EBITDA | EBITDA margin | Operating profit | Operating margin |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | EUR | Actual | 1,695.83 | 879.63 | 408.94 | 24.11% | 344.82 | 20.33% |
| 1000 | EUR | Budget | 1,783.67 | 959.55 | 481.39 | 26.99% | 417.11 | 23.39% |
| 1000 | EUR | Rolling Forecast | 1,749.60 | 935.37 | 463.08 | 26.47% | 399.21 | 22.82% |
| 3000 | INR | Actual | 1,009.77 | 294.73 | -77.77 | -7.70% | -125.67 | -12.45% |
| 3000 | INR | Budget | 989.84 | 246.02 | -142.37 | -14.38% | -193.44 | -19.54% |
| 3000 | INR | Rolling Forecast | 965.35 | 232.05 | -150.01 | -15.54% | -199.10 | -20.62% |
| 2000 | USD | Actual | 857.09 | 401.54 | -25.34 | -2.96% | -64.37 | -7.51% |
| 2000 | USD | Budget | 966.65 | 478.82 | 38.99 | 4.03% | -1.28 | -0.13% |
| 2000 | USD | Rolling Forecast | 911.77 | 438.50 | 6.67 | 0.73% | -33.07 | -3.63% |

## Germany FY2025 Actual vs. Budget

Monetary amounts are in EUR millions. Variance is Actual minus Budget. Margin changes are in percentage points.

| Metric | Actual | Budget | Variance | Relative variance | Assessment |
| --- | ---: | ---: | ---: | ---: | --- |
| Revenue | 1,695.83 | 1,783.67 | -87.84 | -4.92% | Unfavorable |
| Product revenue | 1,214.95 | 1,267.71 | -52.76 | -4.16% | Unfavorable |
| Service revenue | 480.88 | 515.96 | -35.08 | -6.80% | Unfavorable |
| Cost of goods sold | 816.20 | 824.12 | -7.92 | -0.96% | Favorable |
| Gross profit | 879.63 | 959.55 | -79.92 | -8.33% | Unfavorable |
| Gross margin | 51.87% | 53.80% | -1.93 pp | — | Unfavorable |
| Personnel expenses | 315.50 | 320.30 | -4.80 | -1.50% | Favorable |
| Operating expenses | 155.19 | 157.86 | -2.67 | -1.69% | Favorable |
| EBITDA | 408.94 | 481.39 | -72.45 | -15.05% | Unfavorable |
| EBITDA margin | 24.11% | 26.99% | -2.87 pp | — | Unfavorable |
| Depreciation | 64.12 | 64.28 | -0.16 | -0.25% | Favorable |
| Operating profit | 344.82 | 417.11 | -72.29 | -17.33% | Unfavorable |
| Operating margin | 20.33% | 23.39% | -3.05 pp | — | Unfavorable |

### Largest contributors by cost center and GL account

Ranked by absolute operating-profit impact within each direction. Positive impact is favorable.

| Assessment | Cost center | GL account | Actual minus Budget (EUR m) | Profit impact (EUR m) |
| --- | --- | --- | ---: | ---: |
| Favorable | 10000014 | 500000 COGS - Material | -30.11 | +30.11 |
| Favorable | 10000006 | 500000 COGS - Material | -15.12 | +15.12 |
| Favorable | 10000009 | 410000 Revenue - Services | +8.79 | +8.79 |
| Unfavorable | 10000010 | 500000 COGS - Material | +28.82 | -28.82 |
| Unfavorable | 10000001 | 410000 Revenue - Services | -21.91 | -21.91 |
| Unfavorable | 10000013 | 400000 Revenue - Product | -20.08 | -20.08 |

## Independent reconciliation and tests

The raw CSV test independently totals revenue and operating profit in decimal arithmetic for all nine FY2025 company/scenario pairs. It also checks Germany's operating-profit variance against the raw-file totals. All 19 monetary comparisons agreed within half a cent in the respective local currencies.

`.venv/bin/python -B -m pytest -q -p no:cacheprovider` completed with **13 passed**. Tests include source-file equivalence, P&L and margin arithmetic, reversals, scenario comparisons, missing versus zero plan values, currency isolation, variance ranking, prior-year alignment, and period aggregation.

## Methodological limits

EBITDA and operating profit are simplified. Organizational drilldowns show the contribution of the postings in each slice, without overhead allocation. The planned monthly cells provide the comparison grain. Unmatched cells suppress variance for the affected rollup, and a cell absent from both inputs cannot be detected from their union alone. YTD uses the same explicit month cutoff across years and scenarios. December includes closing adjustments.

The supplied Rolling Forecast is a planning comparator. The upstream generator describes quarterly recalibration using earlier months of a synthetic latent series. The local CSV contains no as-of vintage or issue timestamp, and the precise local generator revision remains unverified. These data have no independent out-of-sample validation in this project. The upstream documentation also summarizes coverage as EUR, while the verified local files carry EUR, USD, and INR. Confirm the snapshot and attribution before distribution. [Upstream generator](https://github.com/sapajaykumar/sap-fpa-dataset/blob/main/src/sap_fi_generator.py) · [Upstream datasheet](https://github.com/sapajaykumar/sap-fpa-dataset/blob/main/DATASHEET.md)
