"""Conditional P&L simulation on an immutable, local-currency forecast baseline."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from financial_engine import ACCOUNT_LINES, derive_pnl
from forecast_engine import COMPONENTS, summarize_forecast

COGS = "cost_of_goods_sold"
EXPENSES = tuple(ACCOUNT_LINES.values())
INDEPENDENT = "Independent COGS"
LINKED = "Revenue-linked COGS"
PRESETS = {
    "Baseline": dict.fromkeys(COMPONENTS, 0.0),
    "Upside": dict(zip(COMPONENTS, (0.08, 0.06, -0.02, 0.01, -0.02, 0.0))),
    "Downside": dict(zip(COMPONENTS, (-0.08, -0.05, 0.04, 0.02, 0.03, 0.01))),
}
BRIDGE_COMPONENTS = ("revenue", *EXPENSES)


@dataclass
class ScenarioResult:
    monthly: pd.DataFrame
    quarterly: pd.DataFrame
    annual: pd.DataFrame


def simulate_scenario(baseline, adjustments, *, cost_behavior=INDEPENDENT, name="Custom"):
    """Apply signed percentage changes relative to the original monthly forecast."""
    if cost_behavior not in (INDEPENDENT, LINKED):
        raise ValueError("Choose a supported COGS behavior")
    if set(adjustments) - set(COMPONENTS):
        raise ValueError("Unsupported scenario component")
    rates = pd.Series(PRESETS["Baseline"] | adjustments, dtype=float)
    if not np.isfinite(rates).all() or rates.lt(-1).any():
        raise ValueError("Adjustments must be finite and at least −100%")
    keys = ["company_code", "currency"]
    if baseline.empty or baseline[keys].isna().any().any() or len(baseline[keys].drop_duplicates()) != 1:
        raise ValueError("A scenario requires one company and one currency")
    dates = baseline["month"]
    if (dates.isna().any() or dates.duplicated().any() or not dates.dt.is_month_start.all()
            or dates.dt.year.nunique() != 1
            or set(dates.dt.month) != set(range(1, 13))):
        raise ValueError("A scenario requires one complete year of unique forecast months")
    original = baseline[list(COMPONENTS)]
    if not np.isfinite(original.to_numpy(dtype=float)).all():
        raise ValueError("Forecast components must be finite")
    components = original.mul(1 + rates)
    if cost_behavior == LINKED:
        baseline_revenue = original["product_revenue"] + original["service_revenue"]
        scenario_revenue = components["product_revenue"] + components["service_revenue"]
        if baseline_revenue.le(0).any() or original[COGS].lt(0).any() or scenario_revenue.lt(0).any():
            raise ValueError("Revenue-linked COGS requires positive baseline revenue, nonnegative "
                             "baseline COGS and nonnegative scenario revenue in each month")
        components[COGS] = components[COGS] * (scenario_revenue / baseline_revenue)
    if not np.isfinite(components.to_numpy(dtype=float)).all():
        raise ValueError("Scenario amounts exceed the supported numerical range")

    currency = baseline["currency"].iat[0]
    meta = {"scenario": name, "cost_behavior": cost_behavior, "monetary_unit": f"{currency} whole units",
            "margin_unit": "ratio"}
    if "origin" in baseline:
        meta["origin"] = baseline["origin"].iat[0]
    monthly = pd.concat([baseline[[*keys, "month"]], derive_pnl(components)], axis=1)
    monthly = monthly.sort_values("month").assign(**meta)
    return ScenarioResult(
        monthly, summarize_forecast(monthly, "quarterly").assign(**meta),
        summarize_forecast(monthly, "annual").assign(**meta),
    )


def operating_bridge(baseline, scenario):
    """Return starting profit, signed accounting effects, and ending profit."""
    if any(baseline[key] != scenario[key] for key in ("company_code", "currency", "fiscal_year")):
        raise ValueError("A bridge requires the same company, currency, and fiscal year")
    effects = {key: (scenario[key] - baseline[key]) * (-1 if key in EXPENSES else 1)
               for key in BRIDGE_COMPONENTS}
    start, end = baseline["operating_profit"], scenario["operating_profit"]
    if not np.isclose(start + sum(effects.values()), end, rtol=0, atol=0.005):
        raise ValueError("Scenario operating profit bridge does not reconcile")
    return start, effects, end


def component_sensitivity(baseline, adjustments, cost_behavior, step):
    """Perturb one baseline-relative adjustment by ±step percentage points."""
    if not np.isfinite(step) or step <= 0:
        raise ValueError("Sensitivity step must be positive and finite")
    starting = simulate_scenario(baseline, adjustments, cost_behavior=cost_behavior).annual.iloc[0]
    rows = []
    for metric in COMPONENTS:
        for shift in (-step, step):
            rate = adjustments.get(metric, 0.0) + shift
            response = np.nan
            status = "Calculated"
            try:
                changed = simulate_scenario(baseline, adjustments | {metric: rate},
                                            cost_behavior=cost_behavior).annual.iloc[0]
                response = changed["operating_profit"]
            except ValueError as error:
                status = str(error)
            rows.append({"component": metric, "shift_ratio": shift, "tested_adjustment_ratio": rate,
                         "operating_profit": response, "starting_operating_profit": starting.operating_profit,
                         "profit_impact": response - starting.operating_profit, "status": status})
    return pd.DataFrame(rows)


def revenue_cogs_matrix(baseline, adjustments, cost_behavior, levels):
    """Override both revenue adjustments equally and keep other assumptions fixed."""
    rows = []
    for cogs in levels:
        for revenue in levels:
            changed = adjustments | {"product_revenue": revenue, "service_revenue": revenue, COGS: cogs}
            result = simulate_scenario(baseline, changed, cost_behavior=cost_behavior).annual.iloc[0]
            rows.append({"revenue_adjustment_ratio": revenue, "cogs_adjustment_ratio": cogs,
                         "operating_profit": result.operating_profit, "operating_margin": result.operating_margin,
                         "loss_making": result.operating_profit < 0})
    return pd.DataFrame(rows)


def target_requirements(starting, target_type, target_value=0.0, *, cost_behavior=INDEPENDENT):
    """Solve separate minimum target alternatives from a selected annual scenario."""
    if target_type not in {"Operating profit", "Operating margin", "Break-even"}:
        raise ValueError("Unsupported target type")
    if cost_behavior not in (INDEPENDENT, LINKED) or not np.isfinite(target_value):
        raise ValueError("Invalid target or COGS behavior")
    if target_type == "Break-even":
        target_value = 0.0
    revenue, profit = starting["revenue"], starting["operating_profit"]
    expenses = sum(starting[key] for key in EXPENSES)
    margin_target = target_type == "Operating margin"
    threshold = target_value * revenue if margin_target else target_value
    gap = threshold - profit
    already_met = (not margin_target or revenue > 0) and gap <= 1e-8
    rows = []

    def store(alternative, original, change, reason=""):
        rows.append({
            "alternative": alternative, "starting_amount": original, "required_change": change,
            "required_amount": original - change if alternative == "Expense reduction at unchanged revenue"
            else original + change,
            "change_ratio": change / original if original > 0 else np.nan,
            "status": "Infeasible" if reason else "Already met" if already_met else "Calculated",
            "reason": reason,
        })

    def additional_revenue(slope):
        if already_met:
            return 0.0, ""
        if margin_target and slope == 0 and revenue <= 0 and abs(gap) <= 1e-8:
            return np.nan, "Any positive revenue suffices, with no positive minimum"
        if slope <= 0:
            return np.nan, "Increasing revenue under this cost behavior cannot reach the target"
        change = gap / slope
        if margin_target and abs(revenue + change) <= 1e-8:
            return np.nan, "Any positive revenue above the zero threshold suffices, with no positive minimum"
        if change < 0 or revenue + change < 0 or (margin_target and revenue + change <= 0):
            return np.nan, "No positive-revenue solution from a feasible revenue increase"
        return change, ""

    margin = target_value if margin_target else 0.0
    change, reason = additional_revenue(1 - margin)
    store("Revenue at unchanged expenses", revenue, change, reason)

    reduction = 0.0 if already_met else gap
    reason = ""
    if margin_target and revenue <= 0:
        reduction, reason = np.nan, "Operating margin is undefined at nonpositive revenue"
    elif not already_met and reduction > max(expenses, 0) + 1e-8:
        reason = "Required savings would make total net expenses negative"
    store("Expense reduction at unchanged revenue", expenses, reduction, reason)

    if cost_behavior == LINKED:
        if revenue <= 0 or starting[COGS] < 0:
            change, reason = np.nan, "Linked target requires positive starting revenue and nonnegative COGS"
        else:
            change, reason = additional_revenue(1 - starting[COGS] / revenue - margin)
        store("Revenue with linked COGS", revenue, change, reason)
    return pd.DataFrame(rows).assign(target_type=target_type, target_value=target_value,
                                     target_unit="ratio" if margin_target else starting["currency"],
                                     starting_operating_profit=profit, starting_operating_margin=(
                                         profit / revenue if revenue > 0 else np.nan
                                     ))
