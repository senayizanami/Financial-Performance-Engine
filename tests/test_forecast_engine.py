"""Chronological forecasting, scoring, and financial reconciliation."""

import numpy as np
import pandas as pd
import pytest

from financial_engine import derive_pnl, standardize_financial_data
from forecast_engine import (
    COMPONENTS, SELECTED, backtest, predict, prepare_monthly_actuals, run_forecast,
    score_errors, select_models, summarize_forecast,
)


def sample(values):
    return pd.DataFrame({"value": values}, index=pd.date_range("2022-01-01", periods=len(values), freq="MS"))


@pytest.mark.parametrize("model,expected", [
    ("Naive", [24, 24]),
    ("Seasonal Naive", [13, 14]),
    ("Moving Average", [23, 23]),
    ("Linear Trend", [25, 26]),
    ("Seasonal Trend", [25, 26]),
])
def test_controlled_models_and_future_dates(model, expected):
    forecast = predict(sample(range(1, 25)), model, 2)
    assert forecast["value"].tolist() == pytest.approx(expected)
    assert forecast.index.tolist() == [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01")]


def test_seasonal_effect_and_minimum_history():
    values = np.arange(24, dtype=float) + np.tile([5, *([0] * 11)], 2)
    result = predict(sample(values), "Seasonal Trend", 2)
    assert result["value"].tolist() == pytest.approx([29, 25])
    with pytest.raises(ValueError, match="requires 24"):
        predict(sample(range(23)), "Seasonal Trend", 2)
    assert predict(sample([5, 3, 1]), "Linear Trend", 1).iat[0, 0] == pytest.approx(-1)


def test_metrics_and_zero_denominator():
    result = score_errors([10, -5, 0], [8, -2, 1])
    assert result == pytest.approx({"mae": 2, "rmse": 2.160246899, "wape": 0.4, "bias": 2 / 3})
    zero = score_errors([0, 0], [1, -3])
    assert np.isnan(zero["wape"])
    assert zero["bias"] == -1


def test_missing_actual_component_is_not_filled():
    facts = pd.DataFrame({
        "scenario": "Actual", "company_code": "1000", "currency": "EUR",
        "fiscal_year": 2025, "reporting_month": 1, "line": list(COMPONENTS[:-1]),
    })
    with pytest.raises(ValueError, match="missing an actual P&L component"):
        prepare_monthly_actuals(facts)


@pytest.fixture(scope="module")
def all_history():
    facts = standardize_financial_data()
    return prepare_monthly_actuals(facts.sample(frac=1, random_state=4))


@pytest.fixture(scope="module")
def german_result(all_history):
    return run_forecast(all_history.query("company_code == '1000'"))


def test_preparation_order_coverage_currency_and_missing_month(all_history):
    assert set(zip(all_history.company_code, all_history.currency)) == {
        ("1000", "EUR"), ("2000", "USD"), ("3000", "INR")
    }
    for _, company in all_history.groupby("company_code"):
        assert company["month"].tolist() == pd.date_range("2022-01-01", "2025-12-01", freq="MS").tolist()
    with pytest.raises(ValueError, match="one company and one currency"):
        run_forecast(all_history)
    broken = sample(range(24)).drop(pd.Timestamp("2022-06-01"))
    with pytest.raises(ValueError, match="Missing months"):
        predict(broken, "Naive", 1)


def test_selection_and_holdout_leakage(all_history, german_result):
    germany = all_history.query("company_code == '1000'").copy()
    germany.loc[germany["month"].dt.year.eq(2025), list(COMPONENTS)] *= 2
    alternative = run_forecast(germany)
    pd.testing.assert_frame_equal(german_result.selection, alternative.selection)
    path = alternative.backtests.query("split == 'Final holdout' and horizon == 12")
    original = german_result.backtests.query("split == 'Final holdout' and horizon == 12")
    pd.testing.assert_series_equal(path["forecast"], original["forecast"])
    assert path["actual"].iloc[0] == pytest.approx(2 * original["actual"].iloc[0])
    final = german_result.backtests.query("split == 'Final holdout'")
    assert final["month"].gt(final["origin"]).all()
    assert final["lead"].between(1, final["horizon"]).all()
    validation = german_result.backtests.query("split == 'Validation'")
    assert validation["month"].dt.year.eq(2024).all()
    assert not validation["model"].eq(SELECTED).any()


def test_selection_uses_best_validation_score_and_fallback(german_result, all_history):
    validation = german_result.evaluation.query("split == 'Validation' and horizon == 12")
    for choice in german_result.selection.itertuples():
        assert choice.validation_wape == validation.query("metric == @choice.metric").wape.min()
    limited = all_history.query("company_code == '1000' and month >= '2025-01-01'")
    short = run_forecast(limited)
    assert set(short.selection["model"]) == {"Naive"}
    assert short.selection["criterion"].str.startswith("Fallback").all()
    assert short.monthly.revenue.nunique() == 1

    zero = limited.set_index("month")[list(COMPONENTS)] * 0
    history = pd.concat([zero.set_axis(pd.date_range("2024-01-01", periods=12, freq="MS")), zero])
    paths = backtest(history, "2025-01-01", "2025-12-01", horizons=[12])
    assert select_models(paths)["criterion"].eq("MAE (zero actual denominator)").all()


def test_forward_reconciliation_and_annual_history(german_result):
    months = german_result.monthly
    assert months.month.tolist() == pd.date_range("2026-01-01", "2026-12-01", freq="MS").tolist()
    assert months.origin.eq(pd.Timestamp("2025-12-01")).all()
    assert set(german_result.quarterly.quarter) == {1, 2, 3, 4}
    annual = german_result.annual.iloc[0]
    assert annual.revenue == pytest.approx(annual.product_revenue + annual.service_revenue)
    assert annual.operating_profit == pytest.approx(months.operating_profit.sum())
    assert annual.operating_margin == pytest.approx(annual.operating_profit / annual.revenue)
    assert german_result.baseline.revenue.item() == pytest.approx(1_695_830_588.15, abs=0.005, rel=0)
    zero = months[list(COMPONENTS)].iloc[:1] * 0
    assert derive_pnl(zero)["operating_margin"].isna().all()
    multi = pd.concat([months, months.assign(company_code="2000", currency="USD")])
    assert set(summarize_forecast(multi, "annual")["currency"]) == {"EUR", "USD"}


def test_backtest_counts(german_result):
    scores = german_result.evaluation.query(
        "split == 'Final holdout' and model == @SELECTED and metric == 'revenue'"
    ).set_index("horizon")
    assert scores["origins"].to_dict() == {1: 12, 3: 10, 12: 1}
    assert scores["observations"].to_dict() == {1: 12, 3: 30, 12: 12}
    assert scores["target_months"].eq(12).all()
