# Independent forecast validation

Calculated on 11 December 2026 from the local synthetic SAP-structured actuals. The upstream forecast artifacts, Budget, and supplied Rolling Forecast were excluded from training, selection, and scoring.

## Monthly input audit

Each company has 48 consecutive monthly observations for all six components from January 2022 through December 2025. All observations use local currency. Missing months or missing monthly components stop preparation. The engine retains unusual observations and signed adjustments. The audit flags values outside each component's full-history Tukey fences (1.5 × IQR). Lag-12 correlation is descriptive and uses all 48 months for this audit only. Neither screen changes training.

| Company | Currency | Missing month/component observations | Negative net expense observations | IQR flags | Lag-12 correlation range | FY2025 December close impact on operating profit (local millions) |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| 1000 | EUR | 0 | 0 | 11 | 0.64 to 0.93 | +0.40 |
| 2000 | USD | 0 | 0 | 10 | 0.14 to 0.96 | +1.54 |
| 3000 | INR | 0 | 0 | 11 | 0.66 to 0.95 | +2.58 |

December includes actual periods 13–16, following the validated management calendar. Seasonal models can therefore carry December closing effects into future December estimates. The forecast does not separately project closing adjustments.

## Method and chronology

| Model | Definition | Minimum contiguous months |
| --- | --- | ---: |
| Naive | Repeat the latest observation | 1 |
| Seasonal Naive | Repeat the latest 12 monthly observations in order | 12 |
| Moving Average | Repeat the mean of the latest three observations | 3 |
| Linear Trend | Ordinary least squares on time and an intercept | 3 |
| Seasonal Trend | Ordinary least squares on time, an intercept, and 11 calendar-month indicators | 24 |

Each company/component selects the model with the lowest 12-month WAPE on the path from December 2023 to January–December 2024. The comparison uses common eligible origins. An all-zero actual denominator switches selection to MAE. Ties use the simple-to-complex order shown above. If no eligible annual validation path exists, the fallback is Naive. Selected identities stay fixed throughout the FY2025 holdout.

Backtests expand history at each origin and score full 1-, 3-, and 12-month paths wholly within the target year. Each split and horizon contributes 12/10/1 origins and 12/30/12 forecast points, respectively, spanning 12 distinct target months per horizon. Three-month paths overlap and repeat some target months. The single 12-month holdout origin is December 2024. Short-horizon FY2025 origins may use actuals observed earlier in FY2025. The final forward fit uses all 48 actual months through December 2025. Export dates label each monthly period by its first day. An origin is the close of the labeled month.

MAE is mean absolute error. RMSE is the square root of mean squared error. Both use local currency. WAPE is the sum of absolute errors divided by the sum of absolute actuals, and is undefined when that denominator is zero. Signed bias is mean forecast minus actual in local currency. Positive bias indicates overprediction, including for negative results. Errors and model choices are evaluated within each company and currency. Benchmark P&Ls apply one model to all six components. The selected strategy combines separately selected component models and derives totals from those components.

## Component model choices

Cells show the chosen model and its FY2024 validation WAPE.

| Component | 1000 EUR | 2000 USD | 3000 INR |
| --- | --- | --- | --- |
| Product revenue | Seasonal Naive (10.19%) | Seasonal Trend (9.30%) | Seasonal Naive (5.79%) |
| Service revenue | Seasonal Trend (8.08%) | Seasonal Trend (8.01%) | Seasonal Naive (9.05%) |
| Cost of goods sold | Seasonal Trend (6.51%) | Seasonal Trend (10.25%) | Seasonal Trend (3.78%) |
| Personnel expenses | Seasonal Trend (4.78%) | Seasonal Trend (4.07%) | Seasonal Trend (4.10%) |
| Operating expenses | Seasonal Trend (3.49%) | Seasonal Trend (4.96%) | Seasonal Trend (4.44%) |
| Depreciation | Linear Trend (3.25%) | Moving Average (4.33%) | Moving Average (5.13%) |

## FY2025 final holdout

Selected strategy versus Naive and Seasonal Naive. Monetary errors and bias are in millions of the row currency. WAPE values apply to monthly forecast points within each full path.

| Company | Currency | Line | Horizon | Origins / points | MAE | RMSE | Bias | Selected WAPE | Naive WAPE | Seasonal Naive WAPE |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | EUR | Revenue | 1 | 12 / 12 | 8.11 | 10.03 | -0.54 | 5.74% | 12.84% | 6.14% |
| 1000 | EUR | Revenue | 3 | 10 / 30 | 8.12 | 10.19 | +0.86 | 5.82% | 11.69% | 6.13% |
| 1000 | EUR | Revenue | 12 | 1 / 12 | 7.95 | 9.69 | -0.26 | 5.63% | 29.13% | 6.14% |
| 1000 | EUR | Operating profit | 1 | 12 / 12 | 8.23 | 9.78 | -1.68 | 28.65% | 20.42% | 32.85% |
| 1000 | EUR | Operating profit | 3 | 10 / 30 | 7.55 | 9.13 | +0.19 | 27.35% | 19.79% | 34.09% |
| 1000 | EUR | Operating profit | 12 | 1 / 12 | 7.89 | 9.55 | -3.21 | 27.47% | 40.76% | 32.85% |
| 2000 | USD | Revenue | 1 | 12 / 12 | 2.71 | 3.95 | -0.05 | 3.80% | 17.34% | 5.46% |
| 2000 | USD | Revenue | 3 | 10 / 30 | 3.15 | 4.31 | +0.08 | 4.47% | 15.98% | 6.24% |
| 2000 | USD | Revenue | 12 | 1 / 12 | 2.76 | 3.81 | +0.37 | 3.86% | 34.73% | 5.46% |
| 2000 | USD | Operating profit | 1 | 12 / 12 | 4.09 | 4.68 | +0.66 | 71.15% | 103.41% | 70.62% |
| 2000 | USD | Operating profit | 3 | 10 / 30 | 3.87 | 4.42 | +1.12 | 66.00% | 109.87% | 74.28% |
| 2000 | USD | Operating profit | 12 | 1 / 12 | 4.01 | 4.61 | +0.81 | 69.74% | 74.17% | 70.62% |
| 3000 | INR | Revenue | 1 | 12 / 12 | 9.41 | 11.72 | -9.10 | 11.18% | 15.04% | 11.18% |
| 3000 | INR | Revenue | 3 | 10 / 30 | 8.46 | 10.28 | -8.09 | 10.20% | 16.05% | 10.20% |
| 3000 | INR | Revenue | 12 | 1 / 12 | 9.41 | 11.72 | -9.10 | 11.18% | 20.69% | 11.18% |
| 3000 | INR | Operating profit | 1 | 12 / 12 | 8.95 | 12.12 | -6.79 | 75.17% | 80.20% | 65.59% |
| 3000 | INR | Operating profit | 3 | 10 / 30 | 7.91 | 10.38 | -5.20 | 66.59% | 93.72% | 59.52% |
| 3000 | INR | Operating profit | 12 | 1 / 12 | 8.12 | 11.09 | -5.58 | 68.21% | 156.80% | 65.59% |

At 12 months, selected revenue WAPE is lower than Seasonal Naive in Germany and the US and equal in India. For operating profit the selected strategy is better than Seasonal Naive in Germany and the US and worse in India. Other candidates beat the selected strategy on some holdout outcomes. The holdout results did not change model choices.

## Independent FY2026 projection

Monetary amounts are in millions of the row currency. Differences use FY2025 actuals as the baseline. Growth divides the signed change by the absolute prior-year figure. Margins are recalculated after component aggregation.

| Company | Currency | Revenue | Revenue growth | EBITDA | Operating profit | Operating profit change | Operating margin | Margin change |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 | EUR | 1,724.11 | +1.67% | 345.83 | 278.63 | -66.19 | 16.16% | -4.17 pp |
| 2000 | USD | 908.24 | +5.97% | -27.08 | -65.36 | -0.98 | -7.20% | +0.31 pp |
| 3000 | INR | 1,009.77 | +0.00% | -121.22 | -172.69 | -47.02 | -17.10% | -4.66 pp |

Germany illustrates the management trade-off. The model projects revenue up EUR 28.28m while net expenses rise EUR 94.47m. The forecast operating margin drops from 20.33% to 16.16%. This is a relationship within the forecast and supports reviewing the expense assumptions. The model identifies no operational cause.

## Limits

The 48-month history provides one independent annual holdout origin and a single annual selection path. Model ranks and error differences are descriptive. Operating-profit WAPE can be high where the monthly absolute actual base is small. The selected models extrapolate patterns in synthetic historical data and generate no calibrated prediction intervals. The engine retains negative component predictions and flags them for review. In this run none were negative. Negative forecast profits are retained. The source offers no issue timestamp for the supplied Rolling Forecast, which remains a planning comparator on the historical pages. Monthly and quarterly forecasts, detailed backtest paths and the full candidate scorecard are available in the dashboard and CSV downloads.
