"""Currency-safe management reporting over the validated SAP-structured facts."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from data_loader import load_financial_data, validate_unique_keys

SCENARIOS = {0: "Actual", 1: "Budget", 2: "Rolling Forecast"}
DIMENSIONS = (
    "company_code", "cost_center", "cost_center_group", "profit_center", "gl_account",
)
PLAN_CELL = ("company_code", "cost_center", "profit_center", "gl_account")
ACCOUNT_LINES = {
    "COGS": "cost_of_goods_sold",
    "PERSONNEL": "personnel_expenses",
    "OPEX": "operating_expenses",
    "DEPRECIATION": "depreciation",
}
REVENUE_LINES = {"400000": "product_revenue", "410000": "service_revenue"}
BASE_LINES = [*REVENUE_LINES.values(), *ACCOUNT_LINES.values()]
MARGINS = {"gross_margin": "gross_profit", "ebitda_margin": "ebitda",
           "operating_margin": "operating_profit"}
METRICS = (
    "revenue", "product_revenue", "service_revenue", "cost_of_goods_sold",
    "gross_profit", "gross_margin", "personnel_expenses", "operating_expenses",
    "ebitda", "ebitda_margin", "depreciation", "operating_profit", "operating_margin",
)


def standardize_financial_data(data=None):
    """Return P&L facts in company currency, preserving source and reporting periods."""
    if data is None:
        data = load_financial_data()
    actuals, plans = data["actuals"], data["plans"]
    validate_unique_keys(
        plans, [*PLAN_CELL, "fiscal_year", "fiscal_period", "version"], "Planning cells"
    )
    if not actuals["ledger"].eq("0L").all():
        raise ValueError("Expected actuals from leading ledger 0L")
    for frame, versions in ((actuals, [0]), (plans, [1, 2])):
        if not (frame["version"].isin(versions)
                & frame["version"].map(SCENARIOS).eq(frame["scenario"])).all():
            raise ValueError("Unexpected scenario or version")

    if not (plans["company_currency"].eq(plans["plan_currency"])
            & plans["account_category"].eq(plans["source_account_category"])).all():
        raise ValueError("Planning currency or account category differs from master data")
    if not plans["fiscal_period"].isin(range(1, 13)).all():
        raise ValueError("Expected planning periods 1–12")
    if not actuals["fiscal_period"].isin(range(1, 17)).all():
        raise ValueError("Expected actual periods 1–16")
    posting = actuals["posting_date"].dt
    if not (actuals["fiscal_period"].clip(upper=12).eq(posting.month)
            & actuals["fiscal_year"].eq(posting.year)).all():
        raise ValueError("Actual fiscal periods do not align with calendar posting dates")

    actual_amount = actuals["amount_local_signed"].where(
        actuals["account_category"].ne("REVENUE"), -actuals["amount_local_signed"]
    )
    facts = pd.concat(
        [actuals.assign(amount=actual_amount), plans.assign(amount=plans["amount_plan_raw"])],
        ignore_index=True,
    )
    facts = facts.loc[facts["account_category"].ne("BALANCE_SHEET")].copy()
    facts["line"] = facts["account_category"].map(ACCOUNT_LINES)
    revenue = facts["account_category"].eq("REVENUE")
    facts.loc[revenue, "line"] = facts.loc[revenue, "gl_account"].map(REVENUE_LINES)
    if facts["line"].isna().any() or not np.isfinite(facts["amount"]).all():
        raise ValueError("P&L facts contain an unsupported account or invalid amount")
    required = [*DIMENSIONS, "company_currency", "assigned_profit_center"]
    if facts[required].isna().any().any():
        raise ValueError("P&L facts contain missing organizational dimensions or currency")
    if not facts["profit_center"].eq(facts["assigned_profit_center"]).all():
        raise ValueError("P&L profit center differs from the cost center assignment")
    facts["reporting_month"] = facts["fiscal_period"].clip(upper=12)
    return facts.rename(columns={"company_currency": "currency"})


def _reporting_scope(facts, frequency, through_month, dimensions):
    if len(set(dimensions)) != len(dimensions) or not set(dimensions) <= set(DIMENSIONS):
        raise ValueError("Use distinct supported organizational dimensions")
    keys = ["currency", *dimensions, "fiscal_year"]
    if frequency == "monthly":
        keys.append("reporting_month")
    elif frequency == "quarterly":
        facts = facts.assign(fiscal_quarter=(facts["reporting_month"] - 1) // 3 + 1)
        keys.append("fiscal_quarter")
    elif frequency == "ytd":
        if through_month not in range(1, 13):
            raise ValueError("YTD requires a cutoff month from 1 to 12")
        facts = facts.loc[facts["reporting_month"].le(through_month)].assign(
            through_month=through_month
        )
        keys.append("through_month")
    elif frequency != "annual":
        raise ValueError("Use monthly, quarterly, annual, or ytd frequency")
    if frequency != "ytd" and through_month is not None:
        raise ValueError("The cutoff month applies to YTD reporting")
    if facts["currency"].isna().any():
        raise ValueError("Reporting requires a currency on every fact")
    return facts, keys


def _pnl(facts, keys):
    rows = (
        facts.groupby([*keys, "scenario", "line"], observed=True, dropna=False)["amount"]
        .sum().unstack("line", fill_value=0).reindex(columns=BASE_LINES, fill_value=0)
    )
    return derive_pnl(rows).rename_axis(columns=None).reset_index()


def derive_pnl(components):
    """Derive P&L totals and margins from six monetary components at the given grain."""
    rows = components.copy()
    rows["revenue"] = rows["product_revenue"] + rows["service_revenue"]
    rows["gross_profit"] = rows["revenue"] - rows["cost_of_goods_sold"]
    rows["ebitda"] = rows["gross_profit"] - rows["personnel_expenses"] - rows["operating_expenses"]
    rows["operating_profit"] = rows["ebitda"] - rows["depreciation"]
    revenue = rows["revenue"].where(rows["revenue"].ne(0))
    for margin, profit in MARGINS.items():
        rows[margin] = rows[profit] / revenue
    return rows[list(METRICS)]


def profit_and_loss(
    facts, frequency="annual", dimensions: Sequence[str] = ("company_code",), *, through_month=None
):
    """Aggregate by scenario and currency. Margins are ratios, with zero revenue undefined.

    EBITDA and operating profit use the available categories only. At a dimension slice,
    profit is the contribution of the included postings, without expense allocations.
    """
    scope, keys = _reporting_scope(facts, frequency, through_month, dimensions)
    return _pnl(scope, keys)


def prior_year_comparison(report):
    """Align the same fiscal period and scenario. Monetary growth uses |prior year|.

    Margin movements are percentage points. Monetary growth is a ratio. Missing
    or zero prior-year denominators yield undefined growth.
    """
    keys = [column for column in report.columns if column not in METRICS]
    prior = report.assign(fiscal_year=report["fiscal_year"] + 1)
    result = report.merge(prior, on=keys, how="left", suffixes=("", "_prior"), validate="one_to_one")
    for metric in METRICS:
        base = result[f"{metric}_prior"]
        change = result[metric] - base
        if metric in MARGINS:
            result[f"{metric}_yoy_pp"] = change * 100
        else:
            result[f"{metric}_yoy_growth"] = change / base.abs().where(base.ne(0))
    return result


def variance_analysis(
    facts, scenario, baseline, frequency="annual",
    dimensions: Sequence[str] = ("company_code",), *, through_month=None
):
    """Compare supported scenario pairs with coverage checks at monthly planning-cell grain.

    Monetary variance is scenario minus baseline and percentage variance is relative
    to the absolute baseline. Margin movements are expressed in percentage points.
    A group with unmatched cells retains both observed totals and an undefined variance.
    """
    if (scenario, baseline) not in {
        ("Actual", "Budget"), ("Actual", "Rolling Forecast"), ("Rolling Forecast", "Budget")
    }:
        raise ValueError("Unsupported scenario comparison")

    selected = facts.loc[facts["scenario"].isin([scenario, baseline])]
    scope, keys = _reporting_scope(selected, frequency, through_month, dimensions)
    cell_keys = list(dict.fromkeys([*keys, "reporting_month", *PLAN_CELL]))
    cells = scope[[*cell_keys, "scenario"]].drop_duplicates()
    coverage = (
        cells.groupby(cell_keys, observed=True, dropna=False)["scenario"].nunique().lt(2)
        .groupby(level=keys, dropna=False).sum().rename("unmatched_cells").reset_index()
    )
    report = _pnl(scope, keys)
    current = report.loc[report["scenario"].eq(scenario)].drop(columns="scenario")
    reference = report.loc[report["scenario"].eq(baseline)].drop(columns="scenario")
    current = current.melt(id_vars=keys, var_name="metric", value_name="value")
    reference = reference.melt(id_vars=keys, var_name="metric", value_name="baseline_value")
    result = current.merge(reference, on=[*keys, "metric"], how="outer", validate="one_to_one")
    result = result.merge(coverage, on=keys, validate="many_to_one")
    result["scenario"] = scenario
    result["baseline"] = baseline
    result["complete_coverage"] = result["unmatched_cells"].eq(0)
    change = (result["value"] - result["baseline_value"]).where(result["complete_coverage"])
    margin = result["metric"].isin(MARGINS)
    result["absolute_variance"] = change.where(~margin)
    denominator = result["baseline_value"].abs().where(result["baseline_value"].ne(0))
    result["percentage_variance"] = result["absolute_variance"] / denominator
    result["percentage_point_variance"] = change.where(margin) * 100
    impact = change.where(~result["metric"].isin(ACCOUNT_LINES.values()), -change)
    tolerance = np.where(margin, 1e-12, 0.005)
    result["favorability"] = np.select(
        [impact.isna(), impact.gt(tolerance), impact.lt(-tolerance)],
        ["Unavailable", "Favorable", "Unfavorable"], default="Neutral",
    )
    return result


def largest_variance_contributors(variances, top_n=5, *, split_revenue=True):
    """Rank additive account-line variances by magnitude within each currency and period.

    Pass variances grouped by the desired contributor dimensions, with one scenario pair.
    Use split_revenue=False for a single revenue category.
    """
    if top_n < 1:
        raise ValueError("top_n must be positive")
    direction = ["Favorable", "Unfavorable"]
    lines = BASE_LINES if split_revenue else ["revenue", *ACCOUNT_LINES.values()]
    rows = variances.loc[
        variances["metric"].isin(lines) & variances["favorability"].isin(direction)
    ].copy()
    ranking_keys = ["currency", "scenario", "baseline", "fiscal_year", "favorability"]
    ranking_keys.extend(
        key for key in ("reporting_month", "fiscal_quarter", "through_month") if key in rows
    )
    rows["magnitude"] = rows["absolute_variance"].abs()
    return rows.sort_values("magnitude", ascending=False, kind="stable").groupby(
        ranking_keys, observed=True, sort=False
    ).head(top_n).drop(columns="magnitude")
