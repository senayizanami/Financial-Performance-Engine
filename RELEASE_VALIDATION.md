# Release validation

**Audit date** · 11 December 2026\
**Result** · The local release candidate passed. The project owner deployed the app to Streamlit Community Cloud and completed the manual cloud smoke tests.

## Audit scope and corrections

Reviewed the data loader, three calculation engines, dashboard, tests, release inputs, configuration and source documentation. The application resolves data relative to its own module and uses no runtime external service or secret. The targeted source and release-candidate inventory review found no credentials, private absolute paths or employer-confidential records. This was a repository review and dependency consistency check, with no external vulnerability scan.

- Added a recoverable dashboard error for missing or invalid source CSVs and empty reportable data. It avoids exposing the server filesystem path in the interface.
- Added a warning when a filtered P&L can omit revenue or costs outside the slice. An expense-only view continues to display undefined margins as dashes.
- Expanded independent raw-data reconciliation and added tests for both dashboard safeguards. The seven runtime files suffice for the complete suite. When the classic FI file is present locally, the same source audit also compares it row for row against the Universal Journal.
- Pinned runtime and test dependencies separately. Excluded reference artifacts and duplicate data from Git without deleting them. Added the public setup guide and preserved the upstream data notice.

## Financial validation

The raw CSV test reconstructed **648 reporting rows** across monthly, quarterly, annual and July YTD views. It compared all 13 P&L metrics for three companies, four fiscal years and all three scenarios using independent decimal arithmetic. Monetary values matched within half a cent and margins within 1e-12. Posting dates supplied the month independently of the reporting engine. The test confirmed a nonzero German December 2025 P&L contribution from special periods, verified revenue and expense signs and checked all 79,967 Universal Journal document balances.

The audit also recomputed 90 FY2025 monetary variances and their favorability across all three scenario pairs, and Germany's like-for-like July YTD revenue growth. Regression coverage checks expenses reversed to credit, balance sheet exclusion, missing versus zero comparison amounts, individual company currencies and cent-level waterfall closure. The findings build on [FINANCIAL_VALIDATION.md](FINANCIAL_VALIDATION.md).

## Forecast and scenario validation

The forecast selection uses the 12-month FY2024 path only. FY2025 is the final evaluation period, with expanding origins that use only preceding actuals. The annual holdout origin is December 2024. The FY2026 projection uses the December 2025 close and excludes Budget, the supplied Rolling Forecast and the external benchmarks. Closing adjustments remain in December. A zero WAPE denominator is undefined. A small positive denominator can make WAPE unstable, so MAE, RMSE and signed bias remain visible.

An independent decimal check rebuilt FY2025 actual revenue and operating profit directly from the raw CSV and rescored all 36 annual model/metric/company paths. It checked the Seasonal Naive prediction against the matching 2024 raw month and checked MAE, RMSE, WAPE and bias. Python 3.13 and 3.15 reproduced the same 18 component model choices and the same nine FY2026 annual revenue, EBITDA and operating-profit amounts to the cent. [Forecast details](FORECAST_VALIDATION.md)

An independent monthly calculation reproduced all **18 company/preset/COGS-mode** operating results, nine target alternatives and three representative sensitivity cells. The zero-input case reproduces the forecast. At a 20% German operating-margin target, the required revenue increase is EUR 82.74m with fixed expenses or EUR 228.30m with linked COGS. The US and India linked break-even increases are USD 139.02m and INR 642.44m. The full suite applies those linked adjustments and checks the result against zero. Waterfalls, immutability, monthly-to-annual aggregation, negative and zero baselines, infeasible targets and currency separation are covered. [Scenario details](SCENARIO_VALIDATION.md)

## Dashboard and reproducibility

| Verification | Result |
| --- | --- |
| Existing macOS environment | CPython 3.15.2, 48 passed, 0 failed, 0 skipped |
| Clean macOS arm64 environment running the seven-file release candidate | CPython 3.13.18, 48 passed, 0 failed, 0 skipped |
| Dependency consistency and data loader | `pip check` passed. The loader read 159,934 actual lines and 22,656 plan lines, with zero category, currency and reported mapping mismatches. |
| Local startup | Clean candidate started on loopback with Streamlit 1.68.0 and served the dashboard in Chrome. |
| Browser | All five pages rendered at desktop width and 430 CSS pixels. Scenario result, sensitivity and target tabs rendered. Dragging within monthly revenue preserved the axis and reset remained available. Narrow layouts stack cards and scroll wide tables horizontally. |
| Interaction and exports | Automated dashboard coverage includes all company currencies, the four reporting period types, organizational filtering, scenario comparisons, absence of comparison data, fixed forecasting period, horizon selection, custom scenario controls, sensitivity, targets, reset and CSV values. |
| Linux package availability | All 34 pinned runtime distributions downloaded as compatible CPython 3.13 Linux x86_64 wheels. The local audit checked Linux wheel availability. The hosted app was verified separately through the manual checks below. |

The production manifest pins Streamlit 1.68.0, Plotly 7.2.0, pandas 3.1.2, NumPy 2.5.5 and their resolved runtime dependencies. The development manifest adds pytest 9.2.0 and its additional dependencies. The clean environment was installed from PyPI, then verified against both complete manifests. The existing `.venv` was preserved. For a new deployment, select Python **3.13** in Community Cloud Advanced settings to match the validated release target. Community Cloud runs on Linux. [Deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) · [Dependency guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) · [CPython support table](https://devguide.python.org/versions/)

## Data provenance and repository hygiene

All 33 non-hidden local input and reference files matched the pinned v1.1.2 upstream archive by SHA-256. Zenodo confirms Ajay Kumar and Utkarsh Khaire, version DOI `10.5281/zenodo.22703035`, and the CC BY 4.0 data license. The seven runtime files are unchanged and documented with attribution and the preserved notice. The external benchmarks and paper artifacts are Git-ignored along with the redundant classic FI extract. Upstream code is MIT-licensed and is absent from the candidate. Keep reference artifacts out of any upload unless their specific terms are confirmed. [Data sources and attribution](DATA_SOURCES.md)

The public repository uses the `main` branch. The published file inventory excludes internal development documents, virtual environments, caches, system metadata, workspace secrets, the duplicate CSV and external reference outputs. Temporary testing and browser files were kept outside the workspace. [Public GitHub repository](https://github.com/senayizanami/Financial-Performance-Engine)

## Streamlit Community Cloud verification

The project owner deployed the application and manually confirmed that the public demo opened without authentication. The owner opened Executive Overview, Financial Performance, Cost & Variance Analysis, Forecasting & Model Evaluation, and Scenario & Decision Support, exercised the company filters, and downloaded a CSV. The visual review found no apparent errors. These checks were performed by the owner on the hosted app. The automated test results above refer to the local release audit. [Live Streamlit demo](https://financial-performance-engine-dlpzmnoaqmtbnymxldty9e.streamlit.app)

The owner checked the exported Germany FY2025 P&L against the previously validated reference figures, including revenue, EBITDA, operating profit, operating margin, and budget variances. The raw CSV displayed minor floating-point precision artifacts that were immaterial to the reconciliation and required no release change. [Financial validation](FINANCIAL_VALIDATION.md)

## Remaining release considerations

**Recommended improvements**

- Decide whether to grant a reuse license for the independently written application code. The upstream data and code licenses are separate.
- Run a release-time dependency vulnerability scan and attach a short demonstration or screenshots.

**Optional future enhancements**

- Add another annual holdout when longer compatible history becomes available. The current 48-month history provides one annual holdout origin, and operating-profit errors are substantially higher than revenue errors.
- Revisit the supplied Rolling Forecast only if a verified issue-date snapshot becomes available. Current figures serve as a planning comparator.
