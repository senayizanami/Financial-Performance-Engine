"""Management-reporting fixtures and an independent raw-CSV reconciliation."""

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from financial_engine import (
    largest_variance_contributors,
    prior_year_comparison,
    profit_and_loss,
    standardize_financial_data,
    variance_analysis,
)


@pytest.fixture
def facts():
    def row(account, category, amount, month=1, **overrides):
        return {
            "company_code": "1000", "company_currency": "EUR", "cost_center": "01",
            "cost_center_group": "Sales", "profit_center": "02", "assigned_profit_center": "02",
            "gl_account": account, "account_category": category, "fiscal_year": 2025,
            "fiscal_period": month, "posting_date": pd.Timestamp(2025, min(month, 12), 1),
            "version": 0, "scenario": "Actual", "ledger": "0L",
            "amount_local_signed": amount, **overrides,
        }

    actuals = [
        row("400000", "REVENUE", -100),
        row("410000", "REVENUE", -20),
        row("400000", "REVENUE", 10),
        row("500000", "COGS", 45),
        row("500000", "COGS", -5),
        row("600000", "PERSONNEL", 10),
        row("700000", "OPEX", 15),
        row("780000", "DEPRECIATION", 5),
        row("140000", "BALANCE_SHEET", 120),
        row("400000", "REVENUE", -40, 2),
        row("500000", "COGS", 30, 2),
        row("700000", "OPEX", 3, 16),
    ]
    plans = []
    for version, scenario, product, cogs in (
        (1, "Budget", 80, 50), (2, "Rolling Forecast", 95, 35),
    ):
        for account, category, amount in (
            ("400000", "REVENUE", product), ("410000", "REVENUE", 20),
            ("500000", "COGS", cogs), ("600000", "PERSONNEL", 0),
            ("700000", "OPEX", 15), ("780000", "DEPRECIATION", 5),
        ):
            plan = row(account, category, 0)
            plan.update(version=version, scenario=scenario, plan_currency="EUR",
                        source_account_category=category, amount_plan_raw=amount)
            plans.append(plan)
    return standardize_financial_data(
        {"actuals": pd.DataFrame(actuals), "plans": pd.DataFrame(plans)}
    )


def test_january_pnl_and_signs(facts):
    assert "140000" not in set(facts["gl_account"])
    january = profit_and_loss(facts, "monthly").query("scenario == 'Actual' and reporting_month == 1")
    row = january.iloc[0]
    expected = {
        "product_revenue": 90, "service_revenue": 20, "revenue": 110,
        "cost_of_goods_sold": 40, "gross_profit": 70, "ebitda": 45, "operating_profit": 40,
    }
    assert row[list(expected)].to_dict() == expected
    assert row["gross_margin"] == pytest.approx(0.6363636364)
    assert row["ebitda_margin"] == pytest.approx(0.4090909091)
    assert row["operating_margin"] == pytest.approx(0.3636363636)


def test_periods_and_aggregated_margins(facts):
    actual = facts.query("scenario == 'Actual'")
    monthly = profit_and_loss(actual, "monthly").set_index("reporting_month")
    annual = profit_and_loss(actual).iloc[0]
    quarterly = profit_and_loss(actual, "quarterly").set_index("fiscal_quarter")
    ytd = profit_and_loss(actual, "ytd", through_month=2).iloc[0]
    assert monthly.loc[12, "operating_expenses"] == 3
    assert actual.loc[actual["reporting_month"].eq(12), "fiscal_period"].item() == 16
    assert quarterly.loc[4, "operating_profit"] == -3
    assert annual["operating_profit"] == monthly["operating_profit"].sum() == 47
    assert annual["gross_margin"] == pytest.approx(0.5333333333)
    assert ytd["operating_profit"] == 50
    assert ytd["revenue"] == 150
    assert pd.isna(monthly.loc[12, "gross_margin"])
    assert monthly.loc[12, "revenue"] == 0


@pytest.mark.parametrize(
    "scenario,baseline,revenue,cogs,cogs_direction",
    [
        ("Actual", "Budget", 10, -10, "Favorable"),
        ("Actual", "Rolling Forecast", -5, 5, "Unfavorable"),
        ("Rolling Forecast", "Budget", 15, -15, "Favorable"),
    ],
)
def test_variance_pairs(facts, scenario, baseline, revenue, cogs, cogs_direction):
    january = facts.query("reporting_month == 1")
    report = variance_analysis(january, scenario, baseline).set_index("metric")
    assert report.loc["revenue", "absolute_variance"] == revenue
    assert report.loc["revenue", "favorability"] == ("Favorable" if revenue > 0 else "Unfavorable")
    assert report.loc["cost_of_goods_sold", "absolute_variance"] == cogs
    assert report.loc["cost_of_goods_sold", "favorability"] == cogs_direction


def test_zero_plan_missing_plan_and_contributors(facts):
    variance = variance_analysis(facts, "Actual", "Budget", "monthly")
    jan = variance.query("reporting_month == 1").set_index("metric")
    assert jan.loc["gross_margin", "percentage_point_variance"] == pytest.approx(13.63636364)
    assert jan.loc["personnel_expenses", "baseline_value"] == 0
    assert jan.loc["personnel_expenses", "absolute_variance"] == 10
    assert pd.isna(jan.loc["personnel_expenses", "percentage_variance"])
    assert jan.loc["personnel_expenses", "favorability"] == "Unfavorable"
    feb = variance.query("reporting_month == 2")
    assert feb["baseline_value"].isna().all()
    assert feb["absolute_variance"].isna().all()
    assert set(feb["favorability"]) == {"Unavailable"}
    annual = variance_analysis(facts, "Actual", "Budget")
    assert not annual["complete_coverage"].any()
    assert annual["absolute_variance"].isna().all()
    partial = facts.loc[~(facts["scenario"].eq("Budget") & facts["gl_account"].eq("410000"))]
    partial = variance_analysis(partial.query("reporting_month == 1"), "Actual", "Budget")
    assert partial["baseline_value"].notna().all()
    assert partial["unmatched_cells"].eq(1).all()
    assert partial["absolute_variance"].isna().all()
    leaders = largest_variance_contributors(variance, top_n=1)
    assert len(leaders) == 2
    assert "ebitda" not in set(leaders["metric"])


@pytest.mark.parametrize("dimensions", [(), ("company_code",), ("cost_center", "profit_center"),
                                        ("cost_center_group", "gl_account")])
def test_currency_and_scenario_separation(facts, dimensions):
    extended = pd.concat([facts, facts.assign(currency="USD")], ignore_index=True)
    report = profit_and_loss(extended, dimensions=dimensions)
    assert set(report["currency"]) == {"EUR", "USD"}
    assert set(report["scenario"]) == {"Actual", "Budget", "Rolling Forecast"}
    assert report.groupby("currency")["revenue"].sum().to_dict() == {"EUR": 365, "USD": 365}
    with pytest.raises(ValueError, match="organizational dimensions"):
        profit_and_loss(extended, dimensions=("currency",))


def test_prior_year_matching(facts):
    january = facts.query("scenario == 'Actual' and reporting_month == 1")
    earlier = january.assign(fiscal_year=2024, amount=january["amount"] / 2)
    result = prior_year_comparison(profit_and_loss(pd.concat([january, earlier]), "monthly"))
    first, second = result.sort_values("fiscal_year").itertuples(index=False)
    assert pd.isna(first.revenue_yoy_growth)
    assert second.revenue_prior == 55
    assert second.revenue_yoy_growth == 1
    assert second.gross_margin_yoy_pp == 0


def test_actual_files_represent_same_postings():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    fields = {
        "BUKRS": "RBUKRS", "GJAHR": "GJAHR", "BELNR": "BELNR", "BUDAT": "BUDAT",
        "BLDAT": "BLDAT", "BLART": "BLART", "HKONT": "RACCT", "KOSTL": "RCNTR",
        "PRCTR": "PRCTR", "SHKZG": "DRCRK", "WAERS": "RWCUR", "STBLG": "STBLG",
        "USNAM": "USNAM",
    }
    balances = defaultdict(Decimal)
    classic_path = data_dir / "acdoca_actuals.csv"
    with (data_dir / "acdoca_universal_journal.csv").open(newline="") as journal:
        for uj in csv.DictReader(journal):
            assert uj["DRCRK"] in {"S", "H"}
            amount = Decimal(uj["HSL"])
            assert amount >= 0 if uj["DRCRK"] == "S" else amount <= 0
            balances[uj["RBUKRS"], uj["GJAHR"], uj["BELNR"]] += amount
    assert len(balances) == 79_967
    assert all(balance == 0 for balance in balances.values())
    if classic_path.exists():
        with classic_path.open(newline="") as classic, (
            data_dir / "acdoca_universal_journal.csv"
        ).open(newline="") as journal:
            for fi, uj in zip(csv.DictReader(classic), csv.DictReader(journal), strict=True):
                assert all(fi[source] == uj[target] for source, target in fields.items())
                assert fi["BUZEI"] == str(int(uj["DOCLN"]))
                assert fi["MONAT"] == str(int(uj["POPER"]))
                sign = 1 if fi["SHKZG"] == "S" else -1
                assert Decimal(fi["DMBTR"]) * sign == Decimal(uj["HSL"])
                assert Decimal(fi["WRBTR"]) * sign == Decimal(uj["WSL"])


def test_raw_csv_reconciliation():
    """Reconstruct management P&L directly from source CSV text and decimal amounts."""
    data_dir = Path(__file__).resolve().parents[1] / "data"
    expense_accounts = {
        "cost_of_goods_sold": {"500000", "510000"},
        "personnel_expenses": {"600000", "610000", "620000"},
        "operating_expenses": {"700000", "710000", "720000", "730000", "740000", "750000"},
        "depreciation": {"780000"},
    }
    revenue_accounts = {"400000", "410000"}
    mapping = {account: line for line, accounts in expense_accounts.items() for account in accounts}
    mapping.update({"400000": "product_revenue", "410000": "service_revenue"})
    currencies = {"1000": "EUR", "2000": "USD", "3000": "INR"}
    cells = defaultdict(lambda: defaultdict(Decimal))
    close_net = Decimal(0)
    with (data_dir / "acdoca_universal_journal.csv").open(newline="") as file:
        for record in csv.DictReader(file):
            account = record["RACCT"]
            code = record["RBUKRS"]
            assert record["RWCUR"] == currencies[code]
            if account not in mapping:
                continue
            # The posting date independently identifies the reporting month.
            year, month = map(int, record["BUDAT"][:7].split("-"))
            amount = Decimal(record["HSL"])
            if code == "1000" and year == 2025 and int(record["POPER"]) > 12:
                assert month == 12
                close_net -= amount
            cells[code, year, month, "Actual"][mapping[account]] += (
                -amount if account in revenue_accounts else amount
            )
    assert close_net != 0
    with (data_dir / "plan_versions.csv").open(newline="") as file:
        for record in csv.DictReader(file):
            code = record["BUKRS"]
            assert record["WAERS"] == currencies[code]
            key = code, int(record["GJAHR"]), int(record["MONAT"]), record["VERSION_TXT"]
            cells[key][mapping[record["HKONT"]]] += Decimal(record["DMBTR"])

    def raw_pnl(code, year, months, scenario):
        totals = {line: sum(cells[code, year, month, scenario][line] for month in months)
                  for line in mapping.values()}
        revenue = totals["product_revenue"] + totals["service_revenue"]
        gross = revenue - totals["cost_of_goods_sold"]
        ebitda = gross - totals["personnel_expenses"] - totals["operating_expenses"]
        profit = ebitda - totals["depreciation"]
        return totals | {"revenue": revenue, "gross_profit": gross, "ebitda": ebitda,
                         "operating_profit": profit, "gross_margin": gross / revenue,
                         "ebitda_margin": ebitda / revenue, "operating_margin": profit / revenue}

    facts = standardize_financial_data()
    periods = {"monthly": lambda row: [row.reporting_month],
               "quarterly": lambda row: range(row.fiscal_quarter * 3 - 2, row.fiscal_quarter * 3 + 1),
               "ytd": lambda row: range(1, 8), "annual": lambda row: range(1, 13)}
    for frequency, months_for in periods.items():
        kwargs = {"through_month": 7} if frequency == "ytd" else {}
        report = profit_and_loss(facts, frequency, **kwargs)
        assert len(report) == {"monthly": 432, "quarterly": 144, "ytd": 36, "annual": 36}[frequency]
        for row in report.itertuples():
            expected = raw_pnl(row.company_code, row.fiscal_year, months_for(row), row.scenario)
            assert row.currency == currencies[row.company_code]
            for metric, value in expected.items():
                assert getattr(row, metric) == pytest.approx(
                    float(value), abs=1e-12 if metric.endswith("margin") else .005, rel=0
                )
        if frequency == "ytd":
            prior = prior_year_comparison(report).query(
                "company_code == '1000' and fiscal_year == 2025 and scenario == 'Actual'"
            ).iloc[0]
            current = raw_pnl("1000", 2025, range(1, 8), "Actual")["revenue"]
            previous = raw_pnl("1000", 2024, range(1, 8), "Actual")["revenue"]
            assert prior.revenue_yoy_growth == pytest.approx(float((current - previous) / previous), abs=1e-12)

    for current, reference in [("Actual", "Budget"), ("Actual", "Rolling Forecast"),
                               ("Rolling Forecast", "Budget")]:
        variants = variance_analysis(facts.query("fiscal_year == 2025"), current, reference)
        for row in variants.loc[~variants["metric"].str.endswith("margin")].itertuples():
            left = raw_pnl(row.company_code, 2025, range(1, 13), current)[row.metric]
            right = raw_pnl(row.company_code, 2025, range(1, 13), reference)[row.metric]
            difference = left - right
            impact = -difference if row.metric in expense_accounts else difference
            direction = "Favorable" if impact > Decimal(".005") else (
                "Unfavorable" if impact < Decimal("-.005") else "Neutral"
            )
            assert row.absolute_variance == pytest.approx(float(difference), abs=.005, rel=0)
            assert row.favorability == direction
