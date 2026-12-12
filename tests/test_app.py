"""Streamlit interaction and dashboard financial safeguards."""

from io import BytesIO
import json
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from app import bridge_values
from financial_engine import standardize_financial_data, variance_analysis


@pytest.fixture
def dashboard():
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    result = AppTest.from_file(app_path, default_timeout=15).run()
    assert not result.exception
    return result


def test_default_executive_matches_reconciliation(dashboard):
    metrics = {metric.label: (metric.value, metric.delta) for metric in dashboard.metric}
    assert metrics == {
        "Revenue": ("EUR 1,695.83m", "-EUR 87.84m"),
        "Gross Profit": ("EUR 879.63m", "-EUR 79.92m"),
        "EBITDA": ("EUR 408.94m", "-EUR 72.45m"),
        "Operating Profit": ("EUR 344.82m", "-EUR 72.29m"),
        "Operating Margin": ("20.33%", "-3.05 pp"),
    }
    assert all(metric.proto.color == metric.proto.RED for metric in dashboard.metric)
    assert len(dashboard.get("plotly_chart")) == 4
    assert any("-4.92%" in caption.value for caption in dashboard.caption)
    assert any("revenue +1.7%, operating profit -9.0%" in item.value
               for item in dashboard.markdown)


def test_company_period_and_pnl_export(dashboard, monkeypatch):
    exports = {}

    def capture(label, data, file_name, **kwargs):
        exports[label] = pd.read_csv(BytesIO(data), dtype={"Company code": str})

    monkeypatch.setattr(st, "download_button", capture)
    dashboard.radio(key="page").set_value("Financial Performance").run()
    for company, currency, period in [
        ("2000", "USD", "Quarter"), ("3000", "INR", "Month"), ("1000", "EUR", "YTD"),
    ]:
        dashboard.selectbox(key="company").set_value(company)
        dashboard.selectbox(key="period").set_value(period)
        dashboard.selectbox(key="comparison").set_value("Rolling Forecast")
        dashboard.run()
        assert not dashboard.exception
        if period in {"Month", "YTD"}:
            dashboard.selectbox(key="month").set_value(6).run()
        downloaded = exports["Download P&L CSV"]
        table = dashboard.dataframe[0].value
        assert set(downloaded["Unit"]) == {currency, "%"}
        assert set(downloaded["Monetary unit"]) == {f"{currency} whole units"}
        assert "Unmatched cells" not in table
        assert set(downloaded["Company code"]) == {company}
        assert set(downloaded["Variance baseline"]) == {"Rolling Forecast"}
        expected_label = {"Quarter": "Q4", "Month": "Jun", "YTD": "YTD through Jun"}
        assert set(downloaded["Reporting period"]) == {expected_label[period]}
        assert downloaded.loc[0, "Actual"] == pytest.approx(table.loc[0, "Actual"] * 1e6)
        assert table.loc[5, "Δ amount"] == "—"
        assert downloaded.loc[5, "Actual"] == pytest.approx(table.loc[5, "Actual"])
        if period == "YTD":
            assert downloaded.loc[0, "Actual"] < 1_695_830_000


def test_variance_scenarios_org_filters_and_csv(dashboard, monkeypatch):
    exports = []

    def capture(label, data, file_name, **kwargs):
        exports.append(pd.read_csv(BytesIO(data)))

    monkeypatch.setattr(st, "download_button", capture)
    dashboard.radio(key="page").set_value("Cost & Variance Analysis").run()
    assert {"Actual", "Budget"} <= set(exports[-1].columns)
    chart = json.loads(dashboard.get("plotly_chart")[0].proto.spec)
    assert {trace["name"] for trace in chart["data"]} == {"Favorable", "Unfavorable"}
    left, right = chart["layout"]["xaxis"]["range"]
    assert left < 0 < right
    assert left == -right
    assert "xaxis2" not in chart["layout"]
    assert all(trace["textposition"] == "outside" for trace in chart["data"])
    dashboard.selectbox(key="comparison").set_value("Rolling Forecast").run()
    assert {"Actual", "Rolling Forecast"} <= set(exports[-1].columns)
    dashboard.selectbox(key="cost_subject").set_value("Rolling Forecast").run()
    dashboard.selectbox(key="breakdown").set_value("GL account")
    dashboard.multiselect(key="cost_center").set_value(["10000001"])
    dashboard.multiselect(key="account_category").set_value(["REVENUE"])
    dashboard.run()
    assert not dashboard.exception
    assert {"Rolling Forecast", "Budget"} <= set(exports[-1].columns)
    assert set(exports[-1]["Group"]) == {"410000 · Revenue - Services", "400000 · Revenue - Product"}
    assert set(exports[-1]["Currency"]) == {"EUR"}
    assert set(exports[-1]["Breakdown"]) == {"GL account"}
    assert set(exports[-1]["Monetary unit"]) == {"EUR whole units"}
    assert exports[-1]["Variance amount"].tolist() == pytest.approx(
        (dashboard.dataframe[0].value["Variance amount"] * 1e6).tolist()
    )
    dashboard.multiselect(key="gl_account").set_value(["780000"]).run()
    assert not dashboard.exception
    assert any("No financial records" in notice.value for notice in dashboard.info)
    assert not dashboard.dataframe


@pytest.mark.parametrize("comparison", ["Budget", "Rolling Forecast"])
def test_waterfall_reconciles_every_company_and_month(comparison):
    variances = variance_analysis(standardize_financial_data(), "Actual", comparison, "monthly")
    for _, rows in variances.groupby(["company_code", "fiscal_year", "reporting_month"]):
        start, *changes, end = bridge_values(rows)
        assert start + sum(changes) == end


def test_missing_comparison_hides_bridge_and_preserves_blanks(monkeypatch):
    facts = standardize_financial_data()
    mask = (
        facts["company_code"].eq("1000") & facts["fiscal_year"].eq(2025)
        & facts["scenario"].eq("Budget")
    )
    monkeypatch.setattr("app.load_dashboard_facts", lambda signature: facts.loc[~mask])
    app = AppTest.from_string("from app import main\nmain()", default_timeout=15).run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    assert any("profit bridge requires" in notice.value for notice in app.info)
    app.radio(key="page").set_value("Financial Performance").run()
    assert not app.exception
    table = app.dataframe[0].value
    assert table["Budget"].eq("—").all()
    assert table["Δ amount"].eq("—").all()
    assert table["Assessment"].eq("Unavailable").all()
    assert len(app.warning) == 1


def test_chart_interaction_and_filter_rescale(dashboard):
    proto = dashboard.get("plotly_chart")[0].proto
    config = json.loads(proto.config)
    assert config["scrollZoom"] is False
    assert config["doubleClick"] == "reset+autosize"
    assert "resetScale2d" not in config["modeBarButtonsToRemove"]
    before = json.loads(proto.spec)
    dashboard.selectbox(key="period").set_value("Quarter").run()
    assert not dashboard.exception
    after = json.loads(dashboard.get("plotly_chart")[0].proto.spec)
    assert before["layout"]["dragmode"] is after["layout"]["dragmode"] is False
    assert after["layout"]["xaxis"]["autorange"] is True
    assert after["layout"]["yaxis"]["autorange"] is True
    assert before["data"][0]["x"][-4:] == ["Sep", "Oct", "Nov", "Dec"]
    assert after["data"][0]["x"] == ["Oct", "Nov", "Dec"]
    dashboard.selectbox(key="year").set_value(2022).run()
    assert any("prior-year growth rate is unavailable" in item.value for item in dashboard.caption)


def test_forecast_navigation_currencies_and_raw_exports(dashboard, monkeypatch):
    exports = {}

    def capture(label, data, file_name, **kwargs):
        exports[label] = pd.read_csv(BytesIO(data), dtype={"company_code": str})

    monkeypatch.setattr(st, "download_button", capture)
    dashboard.selectbox(key="year").set_value(2022)
    dashboard.radio(key="page").set_value("Forecasting & Model Evaluation").run()
    for company, currency in [("1000", "EUR"), ("2000", "USD"), ("3000", "INR")]:
        dashboard.selectbox(key="company").set_value(company).run()
        assert not dashboard.exception
        assert "year" not in {widget.key for widget in dashboard.selectbox}
        assert dashboard.metric[0].value.startswith(currency)
        assert set(exports) == {"Monthly forecast", "Annual forecast", "Backtest paths", "Model evaluation"}
        monthly, annual = exports["Monthly forecast"], exports["Annual forecast"]
        assert set(monthly["company_code"]) == {company}
        assert monthly["month"].tolist() == pd.date_range(
            "2026-01-01", periods=12, freq="MS"
        ).strftime("%Y-%m-%d").tolist()
        assert annual["revenue"].item() == pytest.approx(monthly["revenue"].sum(), abs=0.005, rel=0)
        assert set(annual["monetary_unit"]) == {f"{currency} whole units"}
        assert set(exports["Model evaluation"]["split"]) == {"Validation", "Final holdout"}
    dashboard.selectbox(key="forecast_horizon").set_value(3).run()
    assert not dashboard.exception
    assert set(dashboard.dataframe[2].value["Origins"]) == {10}


def test_scenario_controls_reset_and_raw_exports(dashboard, monkeypatch):
    exports = {}

    def capture(label, data, file_name, **kwargs):
        exports[label] = pd.read_csv(BytesIO(data), dtype={"company_code": str})

    monkeypatch.setattr(st, "download_button", capture)
    dashboard.radio(key="page").set_value("Scenario & Decision Support").run()
    assert not dashboard.exception
    assert "year" not in {widget.key for widget in dashboard.selectbox}
    assert [metric.value for metric in dashboard.metric][-2:] == ["EUR 278.63m", "16.16%"]
    assert set(exports) == {"Monthly scenario", "Annual scenario P&L", "Scenario assumptions",
                            "Sensitivity results", "Target results"}
    dashboard.selectbox(key="scenario_preset").set_value("Upside").run()
    assert dashboard.metric[3].value == "EUR 423.96m"
    dashboard.selectbox(key="scenario_cost").set_value("Revenue-linked COGS").run()
    assert dashboard.metric[3].value == "EUR 360.11m"
    dashboard.slider(key="assumption_product_revenue").set_value(10).run()
    assert set(exports["Monthly scenario"]["scenario"]) == {"Custom"}
    annual = exports["Annual scenario P&L"].set_index("scenario")
    monthly = exports["Monthly scenario"]
    assert annual.loc["Custom", "operating_profit"] == pytest.approx(
        monthly["operating_profit"].sum(), abs=.005, rel=0
    )
    assert set(monthly["monetary_unit"]) == {"EUR whole units"}
    assert monthly["month"].tolist() == pd.date_range("2026-01-01", periods=12, freq="MS").strftime(
        "%Y-%m-%d"
    ).tolist()
    bridge = json.loads(dashboard.get("plotly_chart")[1].proto.spec)["data"][0]
    assert bridge["x"][-1] == "Scenario"
    assert sum(bridge["y"][:-1]) == pytest.approx(annual.loc["Custom", "operating_profit"] / 1e6)

    dashboard.button[0].click().run()
    assert dashboard.selectbox(key="scenario_preset").value == "Baseline"
    assert dashboard.selectbox(key="scenario_cost").value == "Independent COGS"
    assert dashboard.metric[3].value == "EUR 278.63m"
    for company, currency, gap in [("2000", "USD", 65.35532662), ("3000", "INR", 172.6856)]:
        dashboard.selectbox(key="company").set_value(company).run()
        assert not dashboard.exception
        target = exports["Target results"]
        assert set(target["company_code"]) == {company}
        assert set(target["currency"]) == {currency}
        assert target["required_change"].tolist() == pytest.approx([gap * 1e6] * 2, abs=100, rel=0)
        assert any("Absolute change shown" in item.value for item in dashboard.caption)
    dashboard.selectbox(key="scenario_target_kind").set_value("Operating margin").run()
    assert not dashboard.exception
    assert set(exports["Target results"]["target_value"]) == {.2}
    assert len(exports["Sensitivity results"]) == 37


def test_release_reports_data_failure_without_local_path(monkeypatch):
    def missing():
        raise FileNotFoundError("/private/example/path/to/data.csv")

    monkeypatch.setattr("app.source_versions", missing)
    result = AppTest.from_string("from app import main\nmain()").run()
    assert not result.exception
    assert "seven required source CSVs" in result.error[0].value
    assert "/private/" not in result.error[0].value


def test_filtered_profit_explains_scope_and_undefined_margin(dashboard):
    dashboard.radio(key="page").set_value("Financial Performance").run()
    dashboard.multiselect(key="account_category").set_value(["OPEX"]).run()
    assert not dashboard.exception
    assert any("selected postings only" in warning.value for warning in dashboard.warning)
    table = dashboard.dataframe[0].value.set_index("Line")
    assert table.loc["Operating Margin", "Actual"] == "—"
