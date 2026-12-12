# Financial scenario validation

Calculated on 11 December 2026 using the independent FY2026 forecast from the December 2025 close. No additional model fitting occurs in the simulator. Each calculation uses one company code and one currency.

## Assumptions and cost behavior

Each input is a percentage adjustment to its corresponding monthly forecast component. In independent mode, each component becomes baseline × (1 + adjustment). In revenue-linked mode, monthly COGS equals the baseline monthly COGS-to-revenue ratio × scenario monthly total revenue × (1 + COGS uplift). The uplift is applied once, with a negative uplift representing lower cost at a given revenue. All remaining expenses follow their explicit input. No pricing, hiring, demand, or other operational response is inferred.

The model derives gross profit, EBITDA and operating profit from the six adjusted components using the shared financial engine. It sums components before calculating quarterly and annual margins. The independent forecast is unchanged. With all inputs at zero, both cost modes reproduce it for the supplied data.

| Preset | Product revenue | Service revenue | COGS / uplift | Personnel | OPEX | Depreciation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 0% | 0% | 0% | 0% | 0% | 0% |
| Upside | +8% | +6% | −2% | +1% | −2% | 0% |
| Downside | −8% | −5% | +4% | +2% | +3% | +1% |
| Custom | User inputs | User inputs | User inputs | User inputs | User inputs | User inputs |

Preset adjustments are illustrative. Editing a preset creates the current Custom scenario. The comparison applies the selected COGS behavior consistently across rows. The reset restores the original zero-adjustment state.

## Sensitivity

The tornado holds the other inputs constant and varies one baseline-relative adjustment by plus or minus the configurable step in percentage points. Linked COGS is recalculated when revenue moves. Out-of-domain points are shown as unavailable. The matrix replaces product and service adjustments with the same multiplier to preserve the baseline revenue mix, and replaces the COGS adjustment. It retains the remaining expense inputs. The 5 × 5 grid uses 0 and plus or minus one and two steps on each axis. Colors diverge at zero operating profit, and negative cells are marked as losses. Neither analysis estimates statistical uncertainty.

## Target planning formulas

Let R be the selected annual scenario revenue, P operating profit, E total net expenses, and C scenario COGS. The absolute gap G equals desired operating profit minus P, or target margin × R minus P for a margin target. A break-even target uses desired profit of zero.

| Separate alternative | Operating profit target or break-even | Operating margin target m |
| --- | --- | --- |
| Revenue increase at unchanged expenses | G | G / (1 − m) |
| Expense savings at unchanged revenue | G | G |
| Revenue increase with linked COGS | G / (1 − C/R) | G / (1 − C/R − m) |

The linked alternative is available in linked mode and assumes proportional scaling of the current revenue mix and monthly profile. C/R is the selected scenario's effective annual COGS rate, including any efficiency uplift, and all other costs stay fixed. Percentage increases divide by current revenue. Expense savings percentages divide by current total net expenses. Nonpositive denominators make those percentages unavailable. A target already met requires zero change. A nonpositive incremental contribution rate, undefined margin or required savings beyond total net expenses can make an alternative infeasible. A scenario margin is undefined at zero revenue. No infeasible calculation is silently clipped.

## Calculated scenario results

Operating profit and revenue are in millions of local currency. Upside and Downside use the presets above.

| Company | Currency | Preset | Revenue | Operating profit, independent COGS | Operating profit, linked COGS |
| --- | --- | --- | ---: | ---: | ---: |
| 1000 | EUR | Baseline | 1,724.11 | 278.63 | 278.63 |
| 1000 | EUR | Upside | 1,851.86 | 423.96 | 360.11 |
| 1000 | EUR | Downside | 1,601.46 | 108.49 | 173.55 |
| 2000 | USD | Baseline | 908.24 | -65.36 | -65.36 |
| 2000 | USD | Upside | 974.76 | 10.74 | -23.81 |
| 2000 | USD | Downside | 844.79 | -159.02 | -124.05 |
| 3000 | INR | Baseline | 1,009.77 | -172.69 | -172.69 |
| 3000 | INR | Upside | 1,085.37 | -82.72 | -136.89 |
| 3000 | INR | Downside | 936.76 | -284.77 | -229.25 |

The US Upside moves above break-even under independent COGS. The same preset stays loss-making when COGS rises with revenue. Neither mode forecasts how costs will behave. They are separate planning assumptions.

## Management examples

Target calculations below start from the independent FY2026 baseline. Required increases and savings are in millions of the named currency. Each cell represents a separate way to close the target gap.

| Company | Target | Increase revenue, fixed expenses | Reduce expenses, fixed revenue | Increase revenue, linked COGS |
| --- | --- | ---: | ---: | ---: |
| 1000 EUR | 20% operating margin | 82.74 (4.80%) | 66.19 (4.58%) | 228.30 (13.24%) |
| 2000 USD | Operating break-even | 65.36 (7.20%) | 65.36 (6.71%) | 139.02 (15.31%) |
| 3000 INR | Operating break-even | 172.69 (17.10%) | 172.69 (14.60%) | 642.44 (63.62%) |

- **Germany.** The baseline margin is 16.16%. The independent Upside reaches 22.89%, while linked Upside reaches 19.45%. Under linked costs this preset remains below a 20% margin target. The target table quantifies how much additional revenue or savings would be needed from the original baseline under each alternative.
- **United States.** Baseline operating profit is −USD 65.36m. Under fixed expenses, the same amount of incremental revenue closes the gap. If COGS rises with revenue, the requirement increases to USD 139.02m.
- **India.** Baseline operating profit is −INR 172.69m. The linked alternative requires INR 642.44m more revenue, or 63.62% of baseline. The scale of the conditional requirement makes the COGS assumption material to any business discussion.

## Verification and limits

Tests reconcile monthly and quarterly figures to annual results, reproduce the forecast at zero assumptions, check immutability and currency guards, verify preset arithmetic and waterfall effects, and independently solve the US and India break-even cases. Dashboard tests exercise presets, reset, linked costs, exports, and company changes. All five pages and the scenario tabs were rendered in desktop Headless Chrome.

The forecast uses synthetic data and has one annual holdout origin. Operating-profit holdout WAPE is much higher than revenue WAPE. Scenarios quantify conditional accounting relationships. The simulator does not establish operational feasibility, causal effects, probabilities, confidence intervals, or optimal decisions. Extreme assumptions are useful as stress tests and can be unrealistic. December retains the source forecast's closing-period conventions.
