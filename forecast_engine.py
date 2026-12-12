"""Independent, local-currency forecasts and chronological model evaluation."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from financial_engine import BASE_LINES, METRICS, derive_pnl, profit_and_loss

COMPONENTS = tuple(BASE_LINES)
MODELS = {
    "Naive": 1,
    "Seasonal Naive": 12,
    "Moving Average": 3,
    "Linear Trend": 3,
    "Seasonal Trend": 24,
}
SELECTED = "Selected strategy"
HORIZONS = (1, 3, 12)
ACTUAL = "Historical Actuals"
FORECAST = "Independently Generated Forecast"


@dataclass
class ForecastResult:
    history: pd.DataFrame
    monthly: pd.DataFrame
    quarterly: pd.DataFrame
    annual: pd.DataFrame
    baseline: pd.DataFrame
    selection: pd.DataFrame
    backtests: pd.DataFrame
    evaluation: pd.DataFrame


def prepare_monthly_actuals(facts):
    """Use the reporting calendar, including December close, and retain currency keys."""
    actual = facts.loc[facts["scenario"].eq("Actual")]
    coverage = actual.groupby(
        ["company_code", "currency", "fiscal_year", "reporting_month"], dropna=False
    )["line"].nunique()
    if not coverage.eq(len(COMPONENTS)).all():
        raise ValueError("A company month is missing an actual P&L component. No amounts are imputed.")
    monthly = profit_and_loss(actual, "monthly")
    monthly["month"] = pd.to_datetime({
        "year": monthly["fiscal_year"], "month": monthly["reporting_month"], "day": 1,
    })
    for code, company in monthly.groupby("company_code"):
        _company_history(company)
    return monthly[["company_code", "currency", "month", *METRICS]].sort_values(
        ["company_code", "month"]
    ).reset_index(drop=True)


def _company_history(company):
    if company.empty or company["company_code"].nunique() != 1 or company["currency"].nunique() != 1:
        raise ValueError("Forecasting requires one company and one currency")
    history = company.set_index("month")[list(COMPONENTS)].sort_index()
    _validate_series(history)
    return history


def _validate_series(history):
    if history.empty:
        raise ValueError("Monthly history is empty")
    expected = pd.date_range(history.index[0], history.index[-1], freq="MS")
    if not history.index.equals(expected):
        raise ValueError("History requires unique, consecutive month starts. Missing months are not imputed.")
    if not np.isfinite(history.to_numpy(dtype=float)).all():
        raise ValueError("History contains missing or non-finite amounts")


def predict(history, model, horizon):
    """Predict all supplied columns from the given origin. Predictions remain signed."""
    _validate_series(history)
    if horizon < 1:
        raise ValueError("Forecast horizon must be positive")
    required = MODELS[model]
    if len(history) < required:
        raise ValueError(f"{model} requires {required} months")
    values = history.to_numpy(dtype=float)
    dates = pd.date_range(history.index[-1] + pd.offsets.MonthBegin(), periods=horizon, freq="MS")
    if model == "Naive":
        projected = np.repeat(values[-1:], horizon, axis=0)
    elif model == "Seasonal Naive":
        projected = values[-12:][np.arange(horizon) % 12]
    elif model == "Moving Average":
        projected = np.repeat(values[-3:].mean(axis=0, keepdims=True), horizon, axis=0)
    else:
        timeline = np.arange(len(history) + horizon)
        design = np.column_stack([np.ones(len(timeline)), timeline])
        if model == "Seasonal Trend":
            months = np.concatenate([history.index.month, dates.month])
            design = np.column_stack([design, months[:, None] == np.arange(2, 13)])
        weights = np.linalg.lstsq(design[:len(history)], values, rcond=None)[0]
        projected = design[len(history):] @ weights
    return pd.DataFrame(projected, index=dates.rename("month"), columns=history.columns)


def score_errors(actual, prediction):
    """Evaluate equal-length matched observations. Bias is mean forecast minus actual."""
    actual, prediction = np.asarray(actual, dtype=float), np.asarray(prediction, dtype=float)
    if actual.ndim != 1 or actual.shape != prediction.shape or not len(actual):
        raise ValueError("Evaluation requires nonempty, matched one-dimensional arrays")
    if not (np.isfinite(actual).all() and np.isfinite(prediction).all()):
        raise ValueError("Evaluation requires finite values")
    errors = prediction - actual
    denominator = np.abs(actual).sum()
    return {
        "mae": np.abs(errors).mean(), "rmse": np.sqrt(np.square(errors).mean()),
        "wape": np.abs(errors).sum() / denominator if denominator else np.nan,
        "bias": errors.mean(),
    }


def backtest(history, target_start, target_end, *, selected=None, horizons=HORIZONS):
    """Expanding origins with entire forecast paths confined to the target window."""
    columns = ["month", "metric", "forecast", "actual", "model", "origin", "horizon", "lead"]
    if history.empty:
        return pd.DataFrame(columns=columns)
    _validate_series(history)
    start, end = pd.Timestamp(target_start), pd.Timestamp(target_end)
    parts = []
    actual = derive_pnl(history)
    for horizon in horizons:
        if horizon < 1:
            raise ValueError("Backtest horizons must be positive")
        for size in range(1, len(history) - horizon + 1):
            target = history.index[size:size + horizon]
            if target[0] < start or target[-1] > end:
                continue
            train = history.iloc[:size]
            candidates = {model: predict(train, model, horizon) for model, minimum in MODELS.items()
                          if size >= minimum}
            if selected and all(model in candidates for model in selected.values()):
                candidates[SELECTED] = pd.DataFrame({
                    metric: candidates[model][metric] for metric, model in selected.items()
                })
            for model, prediction in candidates.items():
                derived = derive_pnl(prediction)
                # Accuracy is reported for monetary lines. Margin changes are reported in pp.
                metrics = [key for key in METRICS if not key.endswith("_margin")]
                part = derived[metrics].stack().rename("forecast").to_frame()
                part["actual"] = actual.loc[target, metrics].stack()
                part.index.names = ["month", "metric"]
                part = part.reset_index().assign(model=model, origin=train.index[-1], horizon=horizon)
                part["lead"] = (part["month"].dt.year - train.index[-1].year) * 12 + (
                    part["month"].dt.month - train.index[-1].month
                )
                parts.append(part)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)


def evaluate(paths):
    rows = []
    for (model, metric, horizon), group in paths.groupby(["model", "metric", "horizon"]):
        rows.append({
            "model": model, "metric": metric, "horizon": horizon,
            "observations": len(group), "origins": group["origin"].nunique(),
            "target_months": group["month"].nunique(),
            "first_target_month": group["month"].min(),
            "last_target_month": group["month"].max(),
            "first_origin_month": group["origin"].min(),
            "last_origin_month": group["origin"].max(),
            **score_errors(group["actual"], group["forecast"]),
        })
    return pd.DataFrame(rows)


def select_models(validation_paths):
    """Minimize 12-month validation WAPE on comparable paths, with a transparent fallback."""
    annual = validation_paths.loc[validation_paths["horizon"].eq(12)]
    rows = []
    for metric in COMPONENTS:
        segment = annual.loc[annual["metric"].eq(metric) & annual["model"].isin(MODELS)]
        if segment.empty:
            rows.append({"metric": metric, "model": "Naive", "criterion": "Fallback: no annual validation path",
                         "validation_wape": np.nan, "validation_mae": np.nan})
            continue
        scores = evaluate(segment).set_index("model").reindex(MODELS).dropna(subset=["observations"])
        scores = scores.loc[scores["origins"].eq(scores["origins"].max())]
        criterion = "WAPE" if scores["wape"].notna().all() else "MAE (zero actual denominator)"
        key = "wape" if criterion == "WAPE" else "mae"
        model = scores.sort_values(key, kind="stable").index[0]
        rows.append({"metric": metric, "model": model, "criterion": criterion,
                     "validation_wape": scores.at[model, "wape"], "validation_mae": scores.at[model, "mae"]})
    return pd.DataFrame(rows)


def summarize_forecast(monthly, frequency):
    """Sum source components by company, currency and period before calculating margins."""
    data = monthly.assign(fiscal_year=monthly["month"].dt.year)
    keys = ["company_code", "currency", "fiscal_year"]
    if frequency == "quarterly":
        data = data.assign(quarter=data["month"].dt.quarter)
        keys.append("quarter")
    elif frequency != "annual":
        raise ValueError("Summary frequency must be quarterly or annual")
    return derive_pnl(data.groupby(keys)[list(COMPONENTS)].sum()).reset_index()


def run_forecast(company, *, validation_year=2024, holdout_year=2025):
    """Lock model choices before the holdout, then refit through the holdout year end."""
    if validation_year >= holdout_year:
        raise ValueError("The selection year must precede the final evaluation year")
    history = _company_history(company)
    origin = pd.Timestamp(holdout_year, 12, 1)
    if history.index[-1] < origin or history.index[0] > pd.Timestamp(holdout_year, 1, 1):
        raise ValueError("The final evaluation requires a complete holdout calendar year")
    history = history.loc[:origin]
    before_holdout = history.loc[history.index.year < holdout_year]
    validation = backtest(before_holdout, f"{validation_year}-01-01", f"{validation_year}-12-01")
    selection = select_models(validation)
    selected = selection.set_index("metric")["model"].to_dict()
    final = backtest(history, f"{holdout_year}-01-01", f"{holdout_year}-12-01", selected=selected)
    code, currency = company[["company_code", "currency"]].iloc[0]
    meta = {"company_code": code, "currency": currency, "monetary_unit": f"{currency} whole units"}
    combined = pd.concat([validation.assign(split="Validation"), final.assign(split="Final holdout")],
                         ignore_index=True).assign(**meta)
    evaluation = pd.concat(
        [evaluate(paths).assign(split=split) for split, paths in combined.groupby("split")],
        ignore_index=True,
    ).assign(**meta, wape_unit="ratio")

    monthly = derive_pnl(pd.DataFrame({
        metric: predict(history[[metric]], model, 12)[metric] for metric, model in selected.items()
    })).reset_index().assign(**meta, scenario=FORECAST, origin=origin, margin_unit="ratio")
    monthly["negative_components"] = monthly[list(COMPONENTS)].apply(
        lambda row: ", ".join(row.index[row.lt(0)]), axis=1
    )
    actual = derive_pnl(history).reset_index().assign(**meta, scenario=ACTUAL)
    baseline = summarize_forecast(actual.loc[actual["month"].dt.year.eq(holdout_year)], "annual")
    return ForecastResult(
        history=actual, monthly=monthly,
        quarterly=summarize_forecast(monthly, "quarterly").assign(
            **meta, scenario=FORECAST, origin=origin, margin_unit="ratio"
        ),
        annual=summarize_forecast(monthly, "annual").assign(
            **meta, scenario=FORECAST, origin=origin, margin_unit="ratio"
        ),
        baseline=baseline, selection=selection.assign(**meta),
        backtests=combined, evaluation=evaluation,
    )
