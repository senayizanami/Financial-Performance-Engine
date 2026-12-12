# Financial Performance & Forecasting Engine

**An Interactive Business Intelligence and Decision Support Application**

**[Open the live Streamlit demo](https://financial-performance-engine-dlpzmnoaqmtbnymxldty9e.streamlit.app)**

Finance and business teams need to understand where results diverge from plan, what the current outlook implies for profitability, and how much performance must change to reach a target. This application connects those decisions in one workflow. Finance business partners, business-unit leaders, and commercial or product managers can review the P&L, investigate variance drivers, assess an independent forecast, and test the assumptions behind a margin or break-even target.

This independent portfolio project uses externally sourced, synthetic SAP-structured financial data. It does not represent actual company performance.

## Application preview

![Executive Overview showing Germany FY2025 performance against Budget, with revenue and operating profit trends](docs/screenshots/executive_overview.png)

The other four views are shown here. [Financial Performance](docs/screenshots/financial_performance.png) · [Cost & Variance Analysis](docs/screenshots/cost_variance_analysis.png) · [Forecasting & Model Evaluation](docs/screenshots/forecasting_model_evaluation.png) · [Scenario & Decision Support](docs/screenshots/scenario_decision_support.png)

## What managers can do

| Module | Decision supported |
| --- | --- |
| Executive Overview | Assess performance against plan and see how revenue and expense movements contributed to operating profit. |
| Financial Performance | Compare Actual, Budget, and supplied Rolling Forecast, and compare the same reporting period with the prior year. |
| Cost & Variance Analysis | Identify the largest favorable and unfavorable variances by cost center, profit center, or account. |
| Forecasting & Model Evaluation | Review the independent FY2026 outlook and judge forecast reliability against transparent benchmarks. |
| Scenario & Decision Support | Compare assumptions, test sensitivity to revenue and COGS, and quantify what a margin or break-even target would require. |

## Selected findings from the synthetic data

| Example | Management takeaway |
| --- | --- |
| **Germany FY2025 vs. Budget.** Revenue was EUR 87.84m below Budget (−4.92%) and operating profit was EUR 72.29m below Budget (−17.33%). | Lower net expenses partially offset the revenue shortfall. The variance bridge shows where the gap came from in the accounts and where to investigate further. |
| **Germany FY2026 independent forecast.** Revenue rises 1.67% in the model, while operating margin falls from 20.33% to 16.16% (−4.17 percentage points). | A growing top line can mask deterioration in forecast profitability. The expense assumptions deserve attention alongside the revenue outlook. |
| **US FY2026 break-even scenario.** From a forecast operating loss of USD 65.36m, break-even requires USD 65.36m in additional revenue at fixed expenses or USD 139.02m when COGS rises with revenue. | The assumed cost response materially changes the size of the sales target. Each figure is conditional on its own cost assumptions. |

[Financial reconciliation](FINANCIAL_VALIDATION.md) · [Forecast evidence](FORECAST_VALIDATION.md) · [Scenario assumptions and results](SCENARIO_VALIDATION.md)

## Architecture

```mermaid
flowchart LR
    CSV["Seven source CSVs<br/>Actuals, plans, dimensions"] --> Loader["data_loader.py<br/>Load, validate, enrich"]
    Loader --> Finance["financial_engine.py<br/>Reporting facts, P&L, variances"]
    Finance --> Forecast["forecast_engine.py<br/>Monthly actuals, backtests, FY2026 forecast"]
    Forecast --> Scenario["scenario_engine.py<br/>Assumptions, sensitivities, targets"]
    Finance --> App["app.py<br/>Streamlit dashboard, Plotly charts, CSV exports"]
    Forecast --> App
    Scenario --> App
    Finance -. Shared P&L calculations .-> Scenario
```

The loader preserves SAP identifiers and validates join cardinality. The financial layer keeps company currencies separate, maps closing periods to December, and distinguishes missing plan values from genuine zeros.

## Forecasting and scenario methods

**Forecasting.** The engine compares Naive, Seasonal Naive, three-month Moving Average, Linear Trend, and Seasonal Trend on monthly FY2022–2025 actuals. It selects a model for each company and P&L component using the lowest 12-month WAPE on FY2024, then evaluates the fixed choices on FY2025 with chronological 1-, 3-, and 12-month backtests. It reports MAE, RMSE, WAPE, and signed bias. The final fit through December 2025 produces independent FY2026 forecasts. The supplied Rolling Forecast remains a historical planning comparator.

**Scenarios.** The FY2026 forecast is the baseline for percentage adjustments to product and service revenue, COGS, personnel, OPEX, and depreciation. COGS can move independently or follow revenue using the baseline monthly ratio with an explicit efficiency adjustment. One-variable sensitivities and a revenue–COGS matrix show how operating profit responds. Target planning reports separate alternatives, including additional revenue or expense savings, to reach a profit, margin, or break-even target.

## Run locally

**Stack** · CPython 3.13, pandas, NumPy, Streamlit, and Plotly. pytest runs the automated checks, and Git is used for version control.

Clone the repository and run these commands from a POSIX shell. For an existing checkout, start with the virtual environment commands.

```bash
git clone https://github.com/senayizanami/Financial-Performance-Engine.git
cd Financial-Performance-Engine
python3.13 -m venv .venv-release
source .venv-release/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1 --server.headless true
```

Open the dashboard at the local address. [Local Streamlit dashboard](http://127.0.0.1:8501)

Run the checks in the same environment.

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python -B -m pytest -q -p no:cacheprovider
```

## Validation and limitations

The release audit reconciled 648 raw-source reporting rows, independently checked forecast errors and scenario targets, and confirmed 48 passing tests on both the clean Python 3.13 candidate and the original Python 3.15 environment. All five pages were checked in Chrome at desktop and narrow widths. The project owner also smoke-tested the deployed app, including all five pages, company filters, and CSV export. [Release validation](RELEASE_VALIDATION.md)

EBITDA and operating profit use the available account categories. Filtered results describe only the selected postings. The annual forecasting holdout has one origin, and operating-profit errors are substantially higher than revenue errors. Scenario outputs quantify conditional accounting effects. They do not establish probabilities, business causes, or operational feasibility.

## Data attribution and licensing

Ajay Kumar and Utkarsh Khaire (2026), *A Synthetic SAP-Structured FP&A Dataset with Plan Versions*, **v1.1.2**, DOI **10.5281/zenodo.22703035**. The seven runtime CSVs are unmodified and licensed under **CC BY 4.0**. The dataset license applies to the upstream data. No software license has been assigned to the independently implemented application. [Version DOI](https://doi.org/10.5281/zenodo.22703035) · [Upstream source](https://github.com/sapajaykumar/sap-fpa-dataset/tree/v1.1.2) · [Data sources and attribution](DATA_SOURCES.md) · [Preserved data notice](LICENSE-DATA)

## Project development

The project was independently conceived as a portfolio application around management reporting, forecast evaluation, and scenario decisions. Business requirements and financial methodology define the reporting and decision logic. AI assistance supported implementation, documentation, and test development. Validation included direct raw-data reconciliation, chronological backtests, automated checks, and browser review.
