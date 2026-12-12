"""Financial reconciliation and edge cases for assumption-based scenarios."""

import numpy as np
import pandas as pd
import pytest

from financial_engine import standardize_financial_data
from forecast_engine import prepare_monthly_actuals, run_forecast
from scenario_engine import (
    COGS, INDEPENDENT, LINKED, PRESETS, component_sensitivity, operating_bridge,
    revenue_cogs_matrix, simulate_scenario, target_requirements,
)


@pytest.fixture
def monthly():
    return pd.DataFrame({
        "company_code": "1000", "currency": "EUR",
        "month": pd.date_range("2026-01-01", periods=12, freq="MS"),
        "product_revenue": 100.0, "service_revenue": 50.0, COGS: 60.0,
        "personnel_expenses": 30.0, "operating_expenses": 20.0, "depreciation": 10.0,
    })


@pytest.mark.parametrize("behavior", [INDEPENDENT, LINKED])
def test_baseline_and_original_forecast_immutability(monthly, behavior):
    original = monthly.copy(deep=True)
    result = simulate_scenario(monthly, {}, cost_behavior=behavior)
    pd.testing.assert_frame_equal(monthly, original)
    assert result.monthly.operating_profit.tolist() == [30] * 12
    assert result.annual.operating_profit.item() == 360
    assert result.annual.operating_margin.item() == pytest.approx(0.2)


def test_independent_expenses_and_reconciliation(monthly):
    base = simulate_scenario(monthly, {}).annual.iloc[0]
    scenario = simulate_scenario(monthly, {"product_revenue": .1, "personnel_expenses": -.1})
    annual = scenario.annual.iloc[0]
    assert [annual.revenue, annual.gross_profit, annual.ebitda,
            annual.operating_profit] == pytest.approx([1920, 1200, 636, 516])
    assert scenario.monthly.operating_profit.sum() == pytest.approx(
        scenario.quarterly.operating_profit.sum(), abs=.005, rel=0
    )
    assert annual.operating_margin == pytest.approx(0.26875)
    start, effects, end = operating_bridge(base, annual)
    assert start == 360
    assert effects == pytest.approx({"revenue": 120, COGS: 0, "personnel_expenses": 36,
                                    "operating_expenses": 0, "depreciation": 0})
    assert end == pytest.approx(start + sum(effects.values()))


def test_revenue_linked_cogs_and_efficiency(monthly):
    scenario = simulate_scenario(monthly, {"product_revenue": .2, "service_revenue": .2, COGS: -.1},
                                 cost_behavior=LINKED)
    assert scenario.monthly[COGS].tolist() == pytest.approx([64.8] * 12)
    assert scenario.annual.operating_profit.item() == pytest.approx(662.4)
    adjusted = monthly.copy()
    adjusted.loc[0, COGS] = 90
    changed = simulate_scenario(adjusted, {"product_revenue": .2, "service_revenue": .2},
                                cost_behavior=LINKED)
    assert changed.monthly[COGS].iloc[:2].tolist() == pytest.approx([108, 72])


def test_presets_are_transparent(monthly):
    assert set(PRESETS) == {"Baseline", "Upside", "Downside"}
    profits = {name: simulate_scenario(monthly, rates).annual.operating_profit.item()
               for name, rates in PRESETS.items()}
    assert profits == pytest.approx({"Baseline": 360, "Upside": 507.6, "Downside": 189.6})


def test_sensitivity_one_variable_and_revenue_mix(monthly):
    one = component_sensitivity(monthly, {}, LINKED, .1)
    product = one.query("component == 'product_revenue'").sort_values("shift_ratio")
    assert product.profit_impact.tolist() == pytest.approx([-72, 72])
    assert one.query("component == 'cost_of_goods_sold'").profit_impact.tolist() == pytest.approx([72, -72])
    unavailable = component_sensitivity(monthly, {"product_revenue": -1}, INDEPENDENT, .1)
    assert np.isnan(unavailable.query("component == 'product_revenue'").iloc[0].profit_impact)
    matrix = revenue_cogs_matrix(monthly, {"product_revenue": 1.0}, LINKED, [-.1, 0, .1])
    assert len(matrix) == 9
    assert matrix.query("revenue_adjustment_ratio == .1 and cogs_adjustment_ratio == .1").operating_profit.item() == pytest.approx(388.8)


def test_profit_and_margin_target_alternatives(monthly):
    starting = simulate_scenario(monthly, {}, cost_behavior=LINKED).annual.iloc[0]
    profit = target_requirements(starting, "Operating profit", 600, cost_behavior=LINKED)
    assert profit.required_change.tolist() == pytest.approx([240, 240, 400])
    assert profit.required_amount.tolist() == pytest.approx([2040, 1200, 2200])
    margin = target_requirements(starting, "Operating margin", .25, cost_behavior=LINKED)
    assert margin.required_change.tolist() == pytest.approx([120, 90, 257.142857142857])
    assert margin.change_ratio.tolist() == pytest.approx([.0666666667, .0625, .1428571429])
    met = target_requirements(starting, "Break-even")
    assert met.status.eq("Already met").all()
    assert met.required_change.eq(0).all()


def test_infeasible_zero_and_negative_results(monthly):
    row = simulate_scenario(monthly, {}).annual.iloc[0]
    impossible = target_requirements(row, "Operating margin", 1.2, cost_behavior=LINKED)
    assert impossible.status.eq("Infeasible").all()
    zero_revenue = simulate_scenario(monthly, {"product_revenue": -1, "service_revenue": -1}).annual.iloc[0]
    assert pd.isna(zero_revenue.operating_margin)
    assert zero_revenue.operating_profit == -1440
    breaks = target_requirements(zero_revenue, "Break-even", cost_behavior=LINKED)
    assert breaks.required_change.iloc[:2].tolist() == [1440, 1440]
    assert pd.isna(breaks.change_ratio.iat[0])
    assert breaks.status.iat[2] == "Infeasible"
    assert target_requirements(zero_revenue, "Operating margin", .1).status.iat[1] == "Infeasible"
    invalid = monthly.assign(product_revenue=0, service_revenue=0)
    with pytest.raises(ValueError, match="positive baseline revenue"):
        simulate_scenario(invalid, {}, cost_behavior=LINKED)
    with pytest.raises(ValueError, match="at least"):
        simulate_scenario(monthly, {"product_revenue": -1.01})


def test_scope_and_currency_are_guarded(monthly):
    with pytest.raises(ValueError, match="one company and one currency"):
        simulate_scenario(pd.concat([monthly, monthly.assign(currency="USD")]), {})
    with pytest.raises(ValueError, match="complete year"):
        simulate_scenario(monthly.iloc[:-1], {})
    euro = simulate_scenario(monthly, {}).annual.iloc[0]
    dollar = simulate_scenario(monthly.assign(currency="USD"), {}).annual.iloc[0]
    with pytest.raises(ValueError, match="same company, currency"):
        operating_bridge(euro, dollar)


@pytest.mark.parametrize("company,currency,profit_gap,linked_increase", [
    ("2000", "USD", 65.35532662, 139.0225),
    ("3000", "INR", 172.6856, 642.4380),
])
def test_real_loss_making_company_break_even(company, currency, profit_gap, linked_increase):
    facts = standardize_financial_data()
    history = prepare_monthly_actuals(facts.query("company_code == @company"))
    forecast = run_forecast(history)
    outcome = simulate_scenario(forecast.monthly, {}, cost_behavior=LINKED)
    starting = outcome.annual.iloc[0]
    assert starting.currency == currency and starting.operating_profit < 0
    targets = target_requirements(starting, "Break-even", cost_behavior=LINKED)
    assert targets.required_change.to_numpy() / 1e6 == pytest.approx(
        [profit_gap, profit_gap, linked_increase], abs=0.0002, rel=0
    )
    rate = targets.change_ratio.iat[2]
    action = simulate_scenario(forecast.monthly, {"product_revenue": rate, "service_revenue": rate},
                               cost_behavior=LINKED)
    assert action.annual.operating_profit.item() == pytest.approx(0, abs=.005)
