"""Streamlit management reporting backed by the validated financial engine."""

from calendar import month_abbr

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data_loader import DATA_DIR, REQUIRED_FILES
from financial_engine import (
    ACCOUNT_LINES, BASE_LINES, MARGINS, METRICS, PLAN_CELL,
    largest_variance_contributors, prior_year_comparison, profit_and_loss,
    standardize_financial_data, variance_analysis,
)

from forecast_engine import (
    ACTUAL as FORECAST_ACTUAL, COMPONENTS, FORECAST, HORIZONS, SELECTED,
    prepare_monthly_actuals, run_forecast,
)

from scenario_engine import (
    COGS, EXPENSES, INDEPENDENT, LINKED, PRESETS, component_sensitivity,
    operating_bridge, revenue_cogs_matrix, simulate_scenario, target_requirements,
)

NAVY, SLATE, BLUE = "#193659", "#657993", "#4281a9"
GREEN, RED = "#187358", "#b34048"
COLORS = {"Actual": NAVY, "Budget": SLATE, "Rolling Forecast": BLUE,
          "Favorable": GREEN, "Unfavorable": RED}
SCENARIOS = ["Actual", "Budget", "Rolling Forecast"]
LABELS = {metric: metric.replace("_", " ").title().replace("Ebitda", "EBITDA")
          for metric in METRICS}
LABELS["cost_of_goods_sold"] = "Cost of Goods Sold"
MARGINS_LABELS = {LABELS[key] for key in MARGINS}
ORGANIZATION = {
    "Cost center group": ("cost_center_group", "cost_center_group_name"),
    "Cost center": ("cost_center", "cost_center_name"),
    "Profit center": ("profit_center", "profit_center_name"),
    "GL account": ("gl_account", "account_name"),
}
CATEGORIES = {"REVENUE": "Revenue", "COGS": "Cost of goods sold",
              "PERSONNEL": "Personnel", "OPEX": "Operating expenses",
              "DEPRECIATION": "Depreciation"}
BRIDGE = {"revenue": "Revenue", "cost_of_goods_sold": "COGS",
          "personnel_expenses": "Personnel", "operating_expenses": "OPEX",
          "depreciation": "Depreciation"}
COUNTRIES = {"DE": "Germany", "US": "United States", "IN": "India"}
PAGES = ["Executive Overview", "Financial Performance", "Cost & Variance Analysis",
         "Forecasting & Model Evaluation", "Scenario & Decision Support"]


@st.cache_data(show_spinner="Loading financial data…", max_entries=2)
def load_dashboard_facts(source_versions):
    """Cache facts until a required CSV changes."""
    return standardize_financial_data()


def source_versions():
    return tuple((DATA_DIR / file).stat().st_mtime_ns for file in REQUIRED_FILES.values())


def money(value, currency, signed=False):
    if pd.isna(value):
        return "—"
    sign = "-" if value < 0 else "+" if signed else ""
    return f"{sign}{currency} {abs(value) / 1e6:,.2f}m"


def style_chart(fig, height=340):
    fig.update_layout(
        template="plotly_white", height=height, paper_bgcolor="#ffffff", dragmode=False,
        plot_bgcolor="#ffffff", font={"color": NAVY}, margin=dict(l=12, r=18, t=46, b=14),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title_text=""),
        hoverlabel=dict(namelength=-1),
    )
    if fig.layout.xaxis.range is None:
        fig.update_xaxes(autorange=True)
    fig.update_yaxes(autorange=True, gridcolor="#e8eef5", zerolinecolor="#ccd7e4")
    return fig


def show_chart(fig, key, height=340):
    st.plotly_chart(style_chart(fig, height), key=key, config={
        "displaylogo": False, "scrollZoom": False, "doubleClick": "reset+autosize",
        "modeBarButtonsToRemove": ["zoom2d", "pan2d", "select2d", "lasso2d", "zoomIn2d", "zoomOut2d"],
    })


def select_window():
    period = st.sidebar.selectbox("Reporting period", ["Full year", "Quarter", "Month", "YTD"],
                                  key="period")
    if period == "Quarter":
        quarter = st.sidebar.selectbox("Fiscal quarter", [1, 2, 3, 4], index=3,
                                       format_func=lambda value: f"Q{value}", key="quarter")
        return list(range(quarter * 3 - 2, quarter * 3 + 1)), f"Q{quarter}"
    if period in {"Month", "YTD"}:
        month = st.sidebar.selectbox("Through month" if period == "YTD" else "Fiscal month",
                                     range(1, 13), index=11, format_func=month_abbr.__getitem__,
                                     key="month")
        if period == "YTD":
            return list(range(1, month + 1)), f"YTD through {month_abbr[month]}"
        return [month], month_abbr[month]
    return list(range(1, 13)), "Full year"


def filtered_scope(facts, company, months):
    return facts.loc[facts["company_code"].eq(company) & facts["reporting_month"].isin(months)]


def bridge_values(variances):
    """Return starting profit, five signed impacts, and ending profit, in exact cents."""
    rows = variances.set_index("metric").reindex([*BRIDGE, "operating_profit"])
    if rows["absolute_variance"].isna().any():
        return None
    operating = rows.loc["operating_profit"]
    start = round(operating["baseline_value"] * 100)
    end = round(operating["value"] * 100)
    changes = [round(rows.loc[metric, "absolute_variance"] * 100) *
               (-1 if metric in ACCOUNT_LINES.values() else 1) for metric in BRIDGE]
    if start + sum(changes) != end:
        raise ValueError("Operating profit bridge does not reconcile to the cent")
    return [start, *changes, end]


def show_bridge(variances, comparison, currency):
    values = bridge_values(variances)
    if values is None:
        st.info("The profit bridge requires matching monthly planning cells.")
        return
    millions = [value / 1e8 for value in values]
    chart = go.Figure(go.Waterfall(
        x=[comparison, *BRIDGE.values(), "Actual"], y=[*millions[:-1], None],
        measure=["absolute", *(["relative"] * len(BRIDGE)), "total"],
        customdata=[f"{currency} {value / 100:,.2f}" for value in values],
        hovertemplate="%{x}<br>%{customdata}<extra></extra>",
        connector={"line": {"color": "#a5b4c6"}},
        increasing={"marker": {"color": GREEN}}, decreasing={"marker": {"color": RED}},
        totals={"marker": {"color": NAVY}},
    ))
    chart.update_yaxes(title=f"{currency} millions")
    show_chart(chart, "profit_bridge", 365)


def monthly_chart(monthly, metric, currency, months, comparison):
    grid = pd.MultiIndex.from_product([["Actual", comparison], months],
                                      names=["scenario", "reporting_month"])
    points = monthly.set_index(["scenario", "reporting_month"]).reindex(grid).reset_index()
    points["Month"] = points["reporting_month"].map(lambda month: month_abbr[month])
    points["Amount"] = points[metric] / 1e6
    chart = px.line(points.sort_values("reporting_month"), x="Month", y="Amount",
                    color="scenario", markers=True, color_discrete_map=COLORS,
                    category_orders={"scenario": SCENARIOS},
                    labels={"Amount": f"{currency} millions", "scenario": "Scenario"})
    chart.update_traces(connectgaps=False, line_width=3)
    return chart


def composition_chart(report, metrics, currency):
    rows = report.melt(id_vars="scenario", value_vars=metrics, var_name="Line", value_name="Amount")
    rows["Line"] = rows["Line"].map(LABELS)
    rows["Amount"] = rows["Amount"] / 1e6
    return px.bar(rows, x="Line", y="Amount", color="scenario", barmode="group",
                  color_discrete_map=COLORS, category_orders={"scenario": SCENARIOS},
                  labels={"Amount": f"{currency} millions", "scenario": "Scenario", "Line": ""})


def contributor_data(scope, current, baseline, dimension):
    variances = variance_analysis(scope, current, baseline,
                                  dimensions=(dimension,) if dimension else ())
    lines = BASE_LINES if dimension else ["revenue", *ACCOUNT_LINES.values()]
    variances = variances.loc[variances["metric"].isin(lines)].copy()
    observed = scope.loc[scope["scenario"].isin([current, baseline])]
    if dimension:
        pairs = observed[[dimension, "line"]].drop_duplicates().rename(columns={"line": "metric"})
        variances = variances.merge(pairs, on=[dimension, "metric"], validate="one_to_one")
    else:
        observed_lines = observed["line"].replace(dict.fromkeys(BASE_LINES[:2], "revenue"))
        variances = variances.loc[variances["metric"].isin(observed_lines)]
    variances["profit_impact"] = variances["absolute_variance"].where(
        ~variances["metric"].isin(ACCOUNT_LINES.values()), -variances["absolute_variance"]
    )
    variances["Line"] = variances["metric"].map(LABELS)
    if dimension:
        names = dict(ORGANIZATION.values())
        label_map = scope.drop_duplicates(dimension).set_index(dimension)[names[dimension]]
        variances["Group"] = variances[dimension] + " · " + variances[dimension].map(label_map)
    else:
        variances["Group"] = variances["Line"]
    return variances


def ranked_contributors(variances, dimension, top_n):
    return largest_variance_contributors(variances, top_n, split_revenue=bool(dimension))


def historical_insights(history, year, months):
    """Describe like-for-like actual changes when both periods have the same reporting cells."""
    actual = history.loc[history["scenario"].eq("Actual")]
    keys = [*PLAN_CELL, "reporting_month"]
    current = actual.loc[actual["fiscal_year"].eq(year), keys].drop_duplicates()
    prior = actual.loc[actual["fiscal_year"].eq(year - 1), keys].drop_duplicates()
    if (set(current["reporting_month"]) != set(months)
            or set(current.itertuples(index=False, name=None)) != set(prior.itertuples(index=False, name=None))):
        return None, []

    report = profit_and_loss(actual)
    result = prior_year_comparison(report).loc[lambda rows: rows["fiscal_year"].eq(year)].iloc[0]
    revenue, profit = result["revenue_yoy_growth"], result["operating_profit_yoy_growth"]
    detail = []
    if revenue > 0 and result["operating_profit"] < result["operating_profit_prior"]:
        detail.append("Revenue grew while operating profit declined.")
    expense_lines = list(ACCOUNT_LINES.values())
    expenses = result[expense_lines].sum()
    prior_expenses = result[[f"{metric}_prior" for metric in expense_lines]].sum()
    if prior_expenses > 0:
        expense_growth = (expenses - prior_expenses) / prior_expenses
        if pd.notna(revenue) and expense_growth > max(revenue, 0):
            detail.append(f"Expenses grew {expense_growth:.1%}, outpacing revenue ({revenue:+.1%}).")
    for metric in ("gross_margin", "operating_margin"):
        change = result[f"{metric}_yoy_pp"]
        if change < -0.005:
            detail.append(f"{LABELS[metric]} declined {abs(change):.2f} pp year over year.")
    product, service = (result[f"{metric}_yoy_growth"]
                        for metric in ("product_revenue", "service_revenue"))
    if pd.notna(product) and pd.notna(service) and abs(product - service) >= 0.005:
        detail.append(f"Product revenue changed {product:+.1%} and service revenue {service:+.1%}.")
    headline = []
    if pd.notna(revenue):
        headline.append(f"revenue {revenue:+.1%}")
    if pd.notna(profit):
        headline.append(f"operating profit {profit:+.1%}")
    return ", ".join(headline) or None, detail


def executive_summary(scope, history, variance, comparison, currency, months):
    rows = variance.set_index("metric")
    st.markdown("**Executive summary**")
    complete = rows["complete_coverage"].all()
    if complete:
        revenue = rows.at["revenue", "absolute_variance"]
        expenses = -rows.loc[list(ACCOUNT_LINES.values()), "absolute_variance"].sum()
        if revenue < -0.005 and expenses > 0.005:
            st.markdown(f"Lower net expenses offset **{expenses / abs(revenue):.1%}** of the revenue shortfall "
                        f"versus {comparison}.")
        else:
            st.markdown(f"Net expenses contributed **{money(expenses, currency, signed=True)}** to the "
                        f"operating-profit variance versus {comparison}.")
    else:
        st.info("Some comparison data is missing. Variances are unavailable for the selected period.")

    year = scope["fiscal_year"].iat[0]
    prior, developments = historical_insights(history, year, months)
    if prior:
        st.markdown(f"**Vs. same period FY{year - 1}:** {prior}.")
    else:
        st.caption("A comparable prior-year growth rate is unavailable.")
    return complete, developments


def show_insights(scope, complete, developments, comparison, currency):
    if not complete and not developments:
        return
    with st.expander("Management insights"):
        for finding in developments:
            st.markdown(f"- {finding}")
        if complete:
            leading = ranked_contributors(contributor_data(scope, "Actual", comparison, "gl_account"),
                                          "gl_account", top_n=1)
            for row in leading.itertuples():
                st.markdown(f"- **Largest {row.favorability.lower()} contributor** · {row.Group} "
                            f"({money(row.profit_impact, currency, signed=True)} profit impact).")
        st.caption("These are observed financial relationships and accounting contributions. "
                   "Business causes require separate evidence.")


def executive_overview(scope, history, comparison, currency, months):
    report = profit_and_loss(scope)
    variance = variance_analysis(scope, "Actual", comparison)
    if variance.empty:
        st.info("Actual and the selected comparison have no records for this period.")
        return
    rows = variance.set_index("metric")
    for column, metric in zip(st.columns(5), ("revenue", "gross_profit", "ebitda",
                                              "operating_profit", "operating_margin")):
        row = rows.loc[metric]
        is_margin = metric in MARGINS
        value = (f"{row.value:.2%}" if pd.notna(row.value) else "—") if is_margin else money(row.value, currency)
        change = row.percentage_point_variance if is_margin else row.absolute_variance
        delta = (f"{change:+.2f} pp" if is_margin else money(change, currency, signed=True)) if pd.notna(change) else None
        baseline = (f"{row.baseline_value:.2%}" if pd.notna(row.baseline_value) else "—") if is_margin else money(row.baseline_value, currency)
        column.metric(LABELS[metric], value, delta,
                      delta_color="off" if row.favorability == "Neutral" else "normal",
                      border=True)
        relative = row.percentage_variance
        relative_label = f" · {relative:+.2%}" if not is_margin and pd.notna(relative) else ""
        column.caption(f"{comparison} {baseline}{relative_label}")
    complete, developments = executive_summary(scope, history, variance, comparison, currency, months)

    monthly = profit_and_loss(scope.loc[scope["scenario"].isin(["Actual", comparison])], "monthly")
    for column, metric in zip(st.columns(2), ("revenue", "operating_profit")):
        with column:
            st.subheader(f"Monthly {LABELS[metric].lower()}")
            show_chart(monthly_chart(monthly, metric, currency, months, comparison), f"monthly_{metric}")
    st.subheader("Operating profit bridge")
    show_bridge(variance, comparison, currency)
    st.subheader("Revenue and expenses")
    show_chart(composition_chart(report.loc[report["scenario"].isin(["Actual", comparison])],
                                 list(BRIDGE), currency), "revenue_expenses")
    show_insights(scope, complete, developments, comparison, currency)


def financial_table(history, year, scope, comparison, currency):
    report = prior_year_comparison(profit_and_loss(history))
    selected = report.loc[report["fiscal_year"].eq(year)].set_index("scenario")
    actual = selected.reindex(["Actual"]).iloc[0]
    comparison_rows = variance_analysis(scope, "Actual", comparison).set_index("metric").reindex(METRICS)
    rows = []
    for metric in METRICS:
        margin = metric in MARGINS
        factor = 100 if margin else 1
        variance = comparison_rows.loc[metric]
        rows.append({
            "Line": LABELS[metric], "Unit": "%" if margin else currency,
            **{scenario: selected[metric].get(scenario, float("nan")) * factor for scenario in SCENARIOS},
            "Δ amount": variance.absolute_variance, "Δ %": variance.percentage_variance * 100,
            "Δ pp": variance.percentage_point_variance,
            "Assessment": variance.favorability if pd.notna(variance.favorability) else "Unavailable",
            "Prior year": actual[f"{metric}_prior"] * factor,
            "YoY %": None if margin else actual[f"{metric}_yoy_growth"] * 100,
            "YoY pp": actual[f"{metric}_yoy_pp"] if margin else None,
            "Unmatched cells": variance.unmatched_cells,
        })
    return pd.DataFrame(rows)


def csv_bytes(frame):
    return frame.to_csv(index=False).encode("utf-8")


def show_table(frame, key, *, money_columns=(), percent_columns=(), relative_column=None):
    """Style a display-only copy. Export callers retain the original amounts."""
    display = frame.copy()
    money_columns = list(money_columns)
    display[money_columns] = display[money_columns] / 1e6
    margin_rows = display["Line"].isin(MARGINS_LABELS) if "Line" in display else pd.Series(
        False, index=display.index
    )
    display.loc[margin_rows, money_columns] = frame.loc[margin_rows, money_columns]
    formats = dict.fromkeys(money_columns, "{:,.2f}")
    formats.update(dict.fromkeys(percent_columns, "{:+,.2f}%"))
    if relative_column:
        formats[relative_column] = "{:+,.2f}%"
    margin_formats = dict.fromkeys(money_columns, "{:,.2f}%")
    if relative_column:
        margin_formats[relative_column] = "{:+,.2f} pp"

    # The grid renders Arrow nulls as "None" even when Styler supplies a null format.
    # Convert only columns that need a visible dash to display strings.
    text_columns = {}
    for column, formatter in formats.items():
        if display[column].isna().any():
            margin_formatter = margin_formats.get(column, formatter)
            display[column] = [
                "—" if pd.isna(value) else (margin_formatter if is_margin else formatter).format(value)
                for value, is_margin in zip(display[column], margin_rows)
            ]
            text_columns[column] = st.column_config.TextColumn(alignment="right")

    styler = display.style
    for column, formatter in formats.items():
        if column not in text_columns:
            styler.format(formatter, subset=(~margin_rows, [column]))
            styler.format(margin_formats.get(column, formatter), subset=(margin_rows, [column]))
    if key == "pnl_table":
        subtotal = display["Line"].isin(["Revenue", "Gross Profit", "EBITDA", "Operating Profit"])
        styler.set_properties(subset=(subtotal, slice(None)), **{"font-weight": "bold",
                                                               "background-color": "#f0f5fb"})
    if "Assessment" in display:
        styles = {"Favorable": f"color: {GREEN}; background-color: #eaf5ef",
                  "Unfavorable": f"color: {RED}; background-color: #faecee"}
        styler.map(lambda value: styles.get(value, ""), subset=["Assessment"])
    st.dataframe(styler, hide_index=True, width="stretch", key=key, column_config=text_columns)


def financial_performance(scope, history, year, comparison, currency, export_tag, period_label):
    st.subheader("Profit and loss statement")
    st.caption(f"Amounts in {currency} millions. Variance compares Actual with {comparison}.")
    table = financial_table(history, year, scope, comparison, currency)
    headline = table[["Line", *SCENARIOS, "Δ amount", "Assessment"]].copy()
    headline.insert(5, "Δ % / pp", table["Δ %"].combine_first(table["Δ pp"]))
    show_table(headline, "pnl_table", money_columns=[*SCENARIOS, "Δ amount"],
               relative_column="Δ % / pp")
    with st.expander("Prior-year comparison"):
        st.caption("Actuals for the same reporting window. Amounts in local currency millions.")
        prior = table[["Line", "Actual", "Prior year"]].assign(
            **{"YoY % / pp": table["YoY %"].combine_first(table["YoY pp"])}
        )
        show_table(prior, "prior_year_table", money_columns=["Actual", "Prior year"],
                   relative_column="YoY % / pp")
    if table["Unmatched cells"].gt(0).any():
        st.warning("Some monthly comparison cells are unmatched. Affected variances are unavailable.")
    with st.expander("Comparison data quality"):
        missing = table["Unmatched cells"].iat[0]
        if pd.isna(missing):
            st.write("The selected comparison has no reporting cells.")
        else:
            st.write(f"Unmatched monthly planning cells: {int(missing):,}")
    export = table.assign(**{"Company code": scope["company_code"].iat[0], "Fiscal year": year,
                             "Reporting period": period_label, "Variance baseline": comparison,
                             "Monetary unit": f"{currency} whole units"})
    st.download_button("Download P&L CSV", csv_bytes(export), f"pnl-{export_tag}.csv",
                       mime="text/csv", on_click="ignore")
    st.subheader("Product and service revenue")
    show_chart(composition_chart(profit_and_loss(scope), ["product_revenue", "service_revenue"],
                                 currency), "product_mix")

    actual = profit_and_loss(history.loc[history["scenario"].eq("Actual")]).sort_values("fiscal_year")
    actual["Fiscal year"] = actual["fiscal_year"].astype(str)
    st.subheader("Historical performance")
    st.caption("Actuals for the same selected reporting window across fiscal years.")
    left, right = st.columns(2)
    with left:
        st.markdown("**Revenue and profitability**")
        values = actual.assign(**{LABELS[key]: actual[key] / 1e6
                                  for key in ("revenue", "ebitda", "operating_profit")})
        fig = px.line(values, x="Fiscal year", y=["Revenue", "EBITDA", "Operating Profit"],
                      markers=True, color_discrete_sequence=[NAVY, BLUE, SLATE],
                      labels={"value": f"{currency} millions"})
        show_chart(fig, "annual_history")
    with right:
        st.markdown("**Margin development**")
        values = actual.assign(**{LABELS[key]: actual[key] for key in MARGINS})
        fig = px.line(values, x="Fiscal year", y=[LABELS[key] for key in MARGINS],
                      markers=True, color_discrete_sequence=[NAVY, BLUE, SLATE],
                      labels={"value": "Margin"})
        fig.update_yaxes(tickformat=".1%")
        show_chart(fig, "historical_margins")


def organization_filters(scope):
    selected = scope
    with st.sidebar.expander("Organizational filters", expanded=True):
        for label, (dimension, name) in ORGANIZATION.items():
            options = scope.drop_duplicates(dimension).set_index(dimension)[name].to_dict()
            values = st.multiselect(label, sorted(options), key=dimension,
                                    format_func=lambda value, names=options: f"{value} · {names[value]}")
            if values:
                selected = selected.loc[selected[dimension].isin(values)]
        categories = st.multiselect("Account category", list(CATEGORIES), key="account_category",
                                    format_func=CATEGORIES.__getitem__)
        if categories:
            selected = selected.loc[selected["account_category"].isin(categories)]
    return selected


def contributor_chart(leaders, dimension, currency):
    ranked = leaders.sort_values("profit_impact").copy()
    ranked["Contributor"] = (
        ranked[dimension] + " · " + ranked["Line"]
        if dimension and dimension != "gl_account" else ranked["Group"]
    )
    ranked["Impact"] = ranked["profit_impact"] / 1e6
    ranked["Label"] = ranked["Impact"].map(lambda impact: f"{impact:+,.2f}")
    fig = px.bar(ranked, y="Contributor", x="Impact", orientation="h",
                 color="favorability", color_discrete_map=COLORS, text="Label",
                 category_orders={"Contributor": ranked["Contributor"].tolist()},
                 labels={"Impact": f"Profit impact ({currency} millions)", "Contributor": "",
                         "favorability": "Assessment"}, hover_data=["Group"])
    limit = ranked["Impact"].abs().max() * 1.28
    fig.update_layout(barmode="overlay")
    fig.update_traces(textposition="outside", cliponaxis=False, textangle=0)
    fig.update_xaxes(range=[-limit, limit], zeroline=True, zerolinewidth=2, zerolinecolor=SLATE)
    return fig


def cost_analysis(scope, current, baseline, currency, export_tag, period_label):
    mode = st.selectbox("Breakdown", ["Account category", *ORGANIZATION], key="breakdown")
    st.caption(f"{current} vs. {baseline} · Expense reductions are favorable in the variance convention.")
    dimension = ORGANIZATION[mode][0] if mode in ORGANIZATION else None
    details = contributor_data(scope, current, baseline, dimension)
    if details.empty:
        st.info("Neither comparison scenario has records for these filters.")
        return
    leaders = ranked_contributors(details, dimension, top_n=5)
    st.subheader("Largest variance contributors")
    if leaders.empty:
        st.caption("No comparable nonzero deviations for this selection.")
    else:
        show_chart(contributor_chart(leaders, dimension, currency), "variance_drivers",
                   max(300, len(leaders) * 35 + 90))
    st.subheader("Expense composition")
    selected = scope.loc[scope["scenario"].isin([current, baseline])]
    expense_lines = [line for line in ACCOUNT_LINES.values() if line in set(selected["line"])]
    if expense_lines:
        show_chart(composition_chart(profit_and_loss(selected), expense_lines, currency),
                   "expense_composition")
    else:
        st.caption("No expense accounts in this selection.")
    st.subheader("Variance detail")
    if not details["complete_coverage"].all():
        st.info("Some comparison data is missing. Affected variances are blank.")
    detail = details.assign(**{"Variance %": details["percentage_variance"] * 100})
    detail_columns = ["Group", "Line", "currency", "value", "baseline_value",
                      "absolute_variance", "Variance %", "profit_impact",
                      "favorability", "unmatched_cells"]
    detail = detail[detail_columns].rename(columns={
        "currency": "Currency", "value": current, "baseline_value": baseline,
        "absolute_variance": "Variance amount", "profit_impact": "Profit impact",
        "favorability": "Assessment", "unmatched_cells": "Unmatched cells",
    })
    st.caption(f"Amounts in {currency} millions.")
    hidden = ["Unmatched cells", "Currency"]
    if dimension is None or dimension == "gl_account":
        hidden.append("Line")
    show_table(detail.drop(columns=hidden), "variance_table",
               money_columns=[current, baseline, "Variance amount", "Profit impact"],
               percent_columns=["Variance %"])
    with st.expander("Comparison data quality"):
        quality = detail.loc[detail["Unmatched cells"].gt(0), ["Group", "Line", "Unmatched cells"]]
        if quality.empty:
            st.write("All displayed groups have matching monthly comparison cells.")
        else:
            st.dataframe(quality, hide_index=True, width="stretch")
    export = detail.assign(**{"Company code": scope["company_code"].iat[0],
                              "Fiscal year": scope["fiscal_year"].iat[0],
                              "Reporting period": period_label, "Breakdown": mode,
                              "Monetary unit": f"{currency} whole units"})
    st.download_button("Download variance CSV", csv_bytes(export), f"variance-{export_tag}.csv",
                       mime="text/csv", on_click="ignore")


@st.cache_data(show_spinner="Evaluating independent forecasts…", max_entries=6)
def load_forecast_result(source_signature, company):
    facts = load_dashboard_facts(source_signature)
    monthly = prepare_monthly_actuals(facts.loc[facts["company_code"].eq(company)])
    return run_forecast(monthly)


def forecast_timeline(result, metrics, currency):
    combined = pd.concat([result.history, result.monthly], ignore_index=True)
    rows = combined.melt(id_vars=["month", "scenario"], value_vars=metrics,
                         var_name="Line", value_name="Amount")
    rows["Line"] = rows["Line"].map(LABELS)
    rows["Amount"] = rows["Amount"] / 1e6
    chart = px.line(rows, x="month", y="Amount", color="Line", line_dash="scenario",
                    line_dash_map={FORECAST_ACTUAL: "solid", FORECAST: "dash"},
                    color_discrete_sequence=[NAVY, BLUE, SLATE, "#786b90"],
                    labels={"month": "Reporting month", "Amount": f"{currency} millions",
                            "scenario": "Series"})
    chart.add_vline(x=result.monthly["month"].iat[0].to_pydatetime(), line_dash="dot",
                    line_color=SLATE)
    return chart


def forecast_evaluation(result, currency):
    st.subheader("Model evaluation")
    st.caption("Model choice uses only FY2024 12-month validation WAPE for each component. "
               "The fixed choices are then evaluated on FY2025 targets at expanding origins.")
    selection = result.selection[["metric", "model", "criterion", "validation_wape"]].rename(
        columns={"metric": "Component", "model": "Selected model", "criterion": "Criterion",
                 "validation_wape": "Validation WAPE"}
    )
    selection["Component"] = selection["Component"].map(LABELS)
    selection["Validation WAPE"] *= 100
    show_table(selection, "forecast_selection", percent_columns=["Validation WAPE"])

    left, middle, right = st.columns(3)
    split = left.selectbox("Evaluation period", ["Final holdout", "Validation"], key="forecast_split")
    horizon = middle.selectbox("Forecast horizon (months)", HORIZONS, index=2, key="forecast_horizon")
    metric = right.selectbox("Financial line", ["revenue", "operating_profit", "ebitda", *COMPONENTS,
                                              "gross_profit"], format_func=LABELS.__getitem__,
                             key="forecast_metric")
    scores = result.evaluation.query("split == @split and horizon == @horizon and metric == @metric")
    if scores.empty:
        st.info("No eligible forecast paths in this evaluation window.")
        return
    scores = scores[["model", "observations", "origins", "target_months", "mae", "rmse", "wape", "bias"]].rename(
        columns={"model": "Model", "observations": "Forecast points", "origins": "Origins",
                 "target_months": "Distinct months", "mae": "MAE", "rmse": "RMSE",
                 "wape": "WAPE", "bias": "Bias"}
    ).sort_values("WAPE")
    scores["WAPE"] *= 100
    st.caption(f"Errors and signed bias are in {currency} millions. Positive bias means overprediction. "
               "Forecast points can repeat a target month across origins.")
    show_table(scores, "forecast_evaluation", money_columns=["MAE", "RMSE", "Bias"],
               percent_columns=["WAPE"])

    paths = result.backtests.query("split == @split and horizon == @horizon and metric == @metric")
    origin = st.selectbox("Backtest origin", sorted(paths["origin"].unique(), reverse=True),
                          format_func=lambda date: date.strftime("%b %Y"), key="backtest_origin")
    path = paths.loc[paths["origin"].eq(origin)]
    observed = path[["month", "actual"]].drop_duplicates().rename(columns={"actual": "forecast"})
    observed["model"] = "Actual"
    plotted = pd.concat([observed, path[["month", "forecast", "model"]]])
    plotted["Amount"] = plotted["forecast"] / 1e6
    chart = px.line(plotted.sort_values("month"), x="month", y="Amount", color="model",
                    markers=True, color_discrete_sequence=[NAVY, SLATE, BLUE, "#8c7fa3",
                                                          "#506d72", "#5372a0", "#8d9aac"],
                    labels={"Amount": f"{currency} millions", "month": "Target month", "model": "Series"})
    show_chart(chart, "forecast_backtest_graph")


def forecast_page(result, currency):
    current = result.annual.iloc[0]
    prior = result.baseline.iloc[0]
    year = int(current.fiscal_year)
    st.caption(f"Origin: final close of FY{year - 1} · Horizon: Jan–Dec {year} "
               f"· Monthly forecasts in {currency}")
    st.info("Forecasts use historical actuals only. Supplied Budget and Rolling Forecast remain "
            "planning comparators on the historical reporting pages.")
    for column, metric in zip(st.columns(4), ("revenue", "ebitda", "operating_profit", "operating_margin")):
        margin = metric in MARGINS
        change = current[metric] - prior[metric]
        delta = (f"{change * 100:+.2f} pp" if pd.notna(change) else None) if margin else money(
            change, currency, signed=True
        )
        value = (f"{current[metric]:.2%}" if pd.notna(current[metric]) else "—") if margin else money(
            current[metric], currency
        )
        column.metric(f"Forecast {LABELS[metric]}", value, delta, border=True)
        if not margin and prior[metric] != 0:
            column.caption(f"{change / abs(prior[metric]):+.2%} vs. FY{year - 1} actual")
    st.subheader("Management outlook")
    revenue_change = current.revenue - prior.revenue
    profit_change = current.operating_profit - prior.operating_profit
    expense_change = sum(current[key] - prior[key] for key in ACCOUNT_LINES.values())
    st.write(f"The model projects revenue {money(revenue_change, currency, signed=True)} and net expenses "
             f"{money(expense_change, currency, signed=True)} versus FY{year - 1} actuals. "
             f"The projected operating-profit change is {money(profit_change, currency, signed=True)}.")
    if pd.notna(current.operating_margin) and pd.notna(prior.operating_margin):
        delta_pp = (current.operating_margin - prior.operating_margin) * 100
        st.write(f"Projected operating margin moves from {prior.operating_margin:.2%} to "
                 f"{current.operating_margin:.2%} ({delta_pp:+.2f} pp).")
    flagged = result.monthly.loc[result.monthly["negative_components"].ne(""),
                                 ["month", "negative_components"]]
    if not flagged.empty:
        st.warning("Some component forecasts are negative. Values are retained for review.")
        st.dataframe(flagged, hide_index=True)

    for column, metric in zip(st.columns(2), ("revenue", "operating_profit")):
        with column:
            st.subheader(f"Monthly {LABELS[metric].lower()} outlook")
            show_chart(forecast_timeline(result, [metric], currency), f"forecast_{metric}")
    st.subheader("Monthly expense outlook")
    show_chart(forecast_timeline(result, list(ACCOUNT_LINES.values()), currency), "forecast_expenses")
    st.subheader("Quarterly and annual projection")
    st.caption(f"Amounts in {currency} millions. Operating margin is calculated after aggregation.")
    amounts = ["revenue", "gross_profit", "ebitda", "operating_profit"]
    periods = pd.concat([result.quarterly.assign(Period=lambda rows: "Q" + rows["quarter"].astype(str)),
                         result.annual.assign(Period=f"FY{year}")], ignore_index=True)
    outlook = periods[["Period", *amounts, "operating_margin"]].rename(columns=LABELS)
    outlook["Operating Margin"] *= 100
    show_table(outlook, "forecast_outlook", money_columns=[LABELS[key] for key in amounts],
               percent_columns=["Operating Margin"])

    forecast_evaluation(result, currency)
    st.caption("The annual holdout has one December origin. Earlier FY2025 actuals can enter later "
               "short-horizon origins. Results are descriptive, with no calibrated prediction intervals. "
               "December includes special closing periods.")
    st.subheader("Forecast data downloads")
    for column, (label, frame, name) in zip(st.columns(4), [
        ("Monthly forecast", result.monthly, "monthly"),
        ("Annual forecast", result.annual, "annual"),
        ("Backtest paths", result.backtests, "backtests"),
        ("Model evaluation", result.evaluation.merge(
            result.selection[["metric", "model", "criterion", "validation_wape"]].rename(
                columns={"model": "selected_component_model"}), on="metric", how="left", validate="many_to_one"
        ), "evaluation"),
    ]):
        with column:
            st.download_button(label, csv_bytes(frame), f"forecast-{name}-{current.company_code}.csv",
                               mime="text/csv", on_click="ignore")


def set_scenario_preset():
    preset = st.session_state["scenario_preset"]
    inputs = (st.session_state.get("scenario_custom", PRESETS["Baseline"])
              if preset == "Custom" else PRESETS[preset])
    for key, value in inputs.items():
        st.session_state[f"assumption_{key}"] = value * 100


def reset_scenario():
    st.session_state.update(scenario_preset="Baseline", scenario_cost=INDEPENDENT,
                            scenario_custom=PRESETS["Baseline"].copy())
    set_scenario_preset()


def scenario_controls():
    st.subheader("Scenario configuration")
    left, right, reset = st.columns([1, 1.4, 0.85], vertical_alignment="bottom")
    preset = left.selectbox("Load preset", [*PRESETS, "Custom"], key="scenario_preset",
                             on_change=set_scenario_preset)
    behavior = right.selectbox("COGS behavior", [INDEPENDENT, LINKED], key="scenario_cost")
    reset.button("Reset to baseline", on_click=reset_scenario)
    st.caption("Upside and Downside are illustrative. Edits become the current Custom scenario.")
    if behavior == LINKED:
        st.caption("Monthly COGS scales with total revenue at the baseline ratio. The COGS uplift is applied once "
                   "to this linked cost. A negative uplift represents an efficiency improvement.")
    else:
        st.caption("COGS changes only with its own assumption. Every other expense follows its own adjustment.")
    rates = {}
    columns = st.columns(3)
    for index, key in enumerate(COMPONENTS):
        label = "COGS efficiency uplift" if key == COGS and behavior == LINKED else LABELS[key]
        default = PRESETS.get(preset, st.session_state.get("scenario_custom", PRESETS["Baseline"]))
        with columns[index % 3]:
            widget_key = f"assumption_{key}"
            slider_args = {"value": default[key] * 100} if widget_key not in st.session_state else {}
            rates[key] = st.slider(f"{label} (%)", -100.0, 200.0, step=0.5,
                                   key=widget_key, **slider_args) / 100
    changed = rates != PRESETS.get(preset, rates)
    if changed or preset == "Custom":
        st.session_state["scenario_custom"] = rates.copy()
    return "Custom" if changed else preset, behavior, rates


def scenario_overview(base, selected, title, currency):
    starting, ending = base.annual.iloc[0], selected.annual.iloc[0]
    st.subheader(f"{title} vs. independent forecast")
    for column, key in zip(st.columns(5), ("revenue", "gross_profit", "ebitda",
                                           "operating_profit", "operating_margin")):
        old, new = starting[key], ending[key]
        margin = key in MARGINS
        delta = new - old
        if margin:
            value = f"{new:.2%}" if pd.notna(new) else "—"
            change = f"{delta * 100:+.2f} pp" if pd.notna(delta) else None
        else:
            value, change = money(new, currency), money(delta, currency, signed=True)
        column.metric(LABELS[key], value, change, delta_color="off" if delta == 0 else "normal",
                      delta_arrow="off" if delta == 0 else "auto", border=True)
        if not margin:
            if old > 0 and new >= 0:
                column.caption(f"{delta / old:+.2%} vs. baseline")
            elif key in ("gross_profit", "ebitda", "operating_profit"):
                column.caption("Absolute change shown for zero or loss-making results.")
            else:
                column.caption("Relative change unavailable at a nonpositive baseline.")

    start, effects, end = operating_bridge(starting, ending)
    if abs(end - start) < 0.005:
        insight = "The scenario leaves operating profit unchanged."
    else:
        largest = max(effects, key=lambda key: abs(effects[key]))
        direction = "improves" if end > start else "deteriorates"
        insight = (f"Operating profit {direction} by {money(abs(end - start), currency)}. "
                   f"The largest accounting contribution is {LABELS[largest].lower()} "
                   f"at {money(effects[largest], currency, signed=True)}.")
        if effects["revenue"] * sum(effects[key] for key in EXPENSES) < 0:
            insight += " Revenue and net expense changes partly offset each other."
    st.markdown(f"**Management takeaway**  \n{insight}")
    if ending.revenue <= 0 or selected.monthly[list(COMPONENTS)].lt(0).any().any():
        st.warning("The scenario contains nonpositive annual revenue or negative components. "
                   "Review the assumptions and avoid interpreting undefined margins.")

    base_series = "Independent forecast"
    scenario_series = f"{title} scenario"
    timeline = pd.concat([base.monthly.assign(Series=base_series),
                          selected.monthly.assign(Series=scenario_series)])
    timeline["Operating profit"] = timeline["operating_profit"] / 1e6
    left, right = st.columns(2)
    with left:
        st.markdown("**Monthly operating profit**")
        fig = px.line(timeline, x="month", y="Operating profit", color="Series", line_dash="Series",
                      color_discrete_map={base_series: SLATE, scenario_series: NAVY}, markers=True,
                      labels={"month": "Reporting month", "Operating profit": f"{currency} millions"})
        fig.add_hline(y=0, line_color=SLATE, line_dash="dot")
        show_chart(fig, "scenario_monthly_profit")
    with right:
        st.markdown("**Operating profit bridge**")
        values = [start, *effects.values(), end]
        fig = go.Figure(go.Waterfall(
            x=["Baseline", *[BRIDGE[key] for key in effects], "Scenario"],
            y=[*[value / 1e6 for value in values[:-1]], None],
            measure=["absolute", *(["relative"] * len(effects)), "total"],
            customdata=[f"{currency} {value:,.2f}" for value in values],
            hovertemplate="%{x}<br>%{customdata}<extra></extra>",
            increasing={"marker": {"color": GREEN}}, decreasing={"marker": {"color": RED}},
            totals={"marker": {"color": NAVY}}, connector={"line": {"color": SLATE}},
        ))
        fig.update_yaxes(title=f"{currency} millions")
        show_chart(fig, "scenario_bridge")
    st.subheader("Scenario P&L")
    pnl = pd.DataFrame({
        "Line": [LABELS[key] for key in METRICS],
        "Independent forecast": [starting[key] * (100 if key in MARGINS else 1) for key in METRICS],
        "Selected scenario": [ending[key] * (100 if key in MARGINS else 1) for key in METRICS],
        "Change": [(ending[key] - starting[key]) * (100 if key in MARGINS else 1) for key in METRICS],
    })
    pnl = pnl.rename(columns={"Change": "Δ amount"})
    pnl["Δ % / pp"] = [
        (ending[key] - starting[key]) * 100 if key in MARGINS else
        (ending[key] / starting[key] - 1) * 100 if starting[key] > 0 and ending[key] >= 0
        else float("nan") for key in METRICS
    ]
    pnl.loc[pnl["Line"].isin(MARGINS_LABELS), "Δ amount"] = float("nan")
    st.caption(f"Amounts in {currency} millions. Margin changes appear in percentage points.")
    show_table(pnl, "scenario_pnl", money_columns=["Independent forecast", "Selected scenario", "Δ amount"],
               relative_column="Δ % / pp")
    with st.expander("Quarterly operating results"):
        quarters = base.quarterly[["quarter", "revenue", "operating_profit"]].merge(
            selected.quarterly[["quarter", "revenue", "operating_profit"]],
            on="quarter", suffixes=("_base", "_scenario"), validate="one_to_one",
        ).rename(columns={"quarter": "Quarter", "revenue_base": "Forecast revenue",
                          "revenue_scenario": "Scenario revenue", "operating_profit_base": "Forecast operating profit",
                          "operating_profit_scenario": "Scenario operating profit"})
        show_table(quarters, "scenario_quarters", money_columns=quarters.columns[1:])


def scenario_sensitivity(baseline, rates, behavior, currency):
    st.subheader("Sensitivity analysis")
    step = st.slider("Sensitivity step (percentage points)", 2, 50, 10, key="scenario_step") / 100
    st.caption("The tornado shifts one current assumption at a time. Linked COGS responds to revenue changes "
               "only when enabled. Sensitivities are conditional calculations, with no probability attached.")
    one = component_sensitivity(baseline, rates, behavior, step)
    available = one.loc[one["profit_impact"].notna()].copy()
    available["Component"] = available["component"].map(LABELS)
    available["Profit impact"] = available["profit_impact"] / 1e6
    available["Stress"] = available["shift_ratio"].map(lambda value: f"{value * 100:+.0f} pp")
    available["Magnitude"] = available["Profit impact"].abs()
    order = available.groupby("Component")["Magnitude"].max().sort_values().index.tolist()
    if not available.empty:
        fig = px.bar(available, y="Component", x="Profit impact", color="Stress", barmode="overlay",
                     orientation="h", color_discrete_sequence=[SLATE, NAVY],
                     labels={"Profit impact": f"Profit impact ({currency} millions)"})
        fig.update_yaxes(categoryorder="array", categoryarray=order)
        fig.add_vline(x=0, line_color=SLATE)
        show_chart(fig, "scenario_tornado", 380)
        leader = available.loc[available["Magnitude"].idxmax()]
        st.caption(f"Largest tested effect: {leader.Component.lower()} "
                   f"({money(leader.profit_impact, currency, signed=True)}).")
    if len(available) != len(one):
        st.warning("Some sensitivity points exceed the permitted assumption range or linked cost requirements. "
                   "See the sensitivity export for details.")

    st.markdown("**Revenue and COGS sensitivity matrix**")
    st.caption("The grid replaces the two revenue assumptions with one common multiplier to preserve the "
               "baseline revenue mix. It replaces the COGS uplift and retains all other current assumptions.")
    levels = [-2 * step, -step, 0.0, step, 2 * step]
    grid = revenue_cogs_matrix(baseline, rates, behavior, levels)
    values = grid.pivot(index="cogs_adjustment_ratio", columns="revenue_adjustment_ratio",
                        values="operating_profit") / 1e6
    labels = [[f"{value:,.2f}" + (" loss" if value < 0 else "") for value in row]
              for row in values.to_numpy()]
    limit = max(values.abs().max().max(), 0.01)
    fig = go.Figure(go.Heatmap(
        x=[f"{rate:+.0%}" for rate in values.columns], y=[f"{rate:+.0%}" for rate in values.index],
        z=values.to_numpy(), text=labels, texttemplate="%{text}", zmin=-limit, zmax=limit,
        colorscale=[[0, RED], [0.5, "#f5f7fb"], [1, GREEN]],
        colorbar={"title": f"{currency} m"},
        hovertemplate="Revenue %{x}<br>COGS %{y}<br>%{text}<extra></extra>",
    ))
    fig.update_xaxes(title="Total revenue assumption")
    fig.update_yaxes(title="COGS assumption")
    show_chart(fig, "scenario_matrix", 370)
    return pd.concat([one.assign(analysis="One-variable-at-a-time"),
                      grid.assign(analysis="Revenue and COGS matrix")], ignore_index=True)


def scenario_targets(selected, behavior, currency):
    st.subheader("Target planning")
    annual = selected.annual.iloc[0]
    left, right = st.columns(2)
    kind = left.selectbox("Target", ["Break-even", "Operating profit", "Operating margin"],
                          key="scenario_target_kind")
    value = 0.0
    if kind == "Operating profit":
        value = right.number_input(f"Operating profit target ({currency} millions)", -1e6, 1e6,
                                   value=0.0, step=5.0, key="scenario_profit_target") * 1e6
    elif kind == "Operating margin":
        value = right.number_input("Operating margin target (%)", -200.0, 200.0, value=20.0,
                                   step=1.0, key="scenario_margin_target") / 100
    targets = target_requirements(annual, kind, value, cost_behavior=behavior)
    st.caption(f"Amounts in {currency} millions. Each row is a separate alternative from the selected scenario. "
               "The linked alternative preserves the current revenue mix and treats other expenses as fixed.")
    if targets["status"].eq("Already met").any():
        st.info("The selected scenario already meets the target.")
    else:
        gap = (value * annual.revenue if kind == "Operating margin" else value) - annual.operating_profit
        if kind != "Operating margin" or annual.revenue > 0:
            st.info(f"At current revenue, operating profit is {money(gap, currency)} below the target.")
    columns = {"alternative": "Alternative", "starting_amount": "Starting amount",
               "required_change": "Required increase / saving", "required_amount": "Required level",
               "change_ratio": "Required %", "status": "Status", "reason": "Reason"}
    display = targets[list(columns)].rename(columns=columns)
    display["Required %"] *= 100
    show_table(display, "scenario_targets", money_columns=["Starting amount", "Required increase / saving",
               "Required level"], percent_columns=["Required %"])
    return targets


def scenario_page(forecast, currency):
    baseline = forecast.monthly
    title, behavior, rates = scenario_controls()
    year = int(forecast.annual.fiscal_year.iat[0])
    origin = baseline.origin.iat[0]
    st.caption(f"Forecast origin: {origin:%B %Y} close · Scenario period: January–December {year} · {currency}")
    st.warning("These are conditional calculations on synthetic data. The forecast has one annual holdout origin, "
               "and operating-profit forecast errors are substantially higher than revenue errors.")
    assumptions = PRESETS | {"Custom": st.session_state.get("scenario_custom", PRESETS["Baseline"])}
    try:
        cases = {name: simulate_scenario(baseline, adjustments, cost_behavior=behavior, name=name)
                 for name, adjustments in assumptions.items()}
    except ValueError as error:
        st.error(str(error))
        return
    selected = cases[title]
    meta = {"company_code": baseline.company_code.iat[0], "currency": currency,
            "fiscal_year": year, "origin": origin, "cost_behavior": behavior,
            "monetary_unit": f"{currency} whole units"}
    summary, stress, planning = st.tabs(["Scenario results", "Sensitivity", "Target planning"])
    annual = pd.concat([case.annual for case in cases.values()], ignore_index=True)
    assumptions_table = pd.DataFrame(assumptions).rename_axis("component").reset_index()
    with summary:
        scenario_overview(cases["Baseline"], selected, title, currency)
        st.subheader("Annual scenario comparison")
        lines = ["scenario", "revenue", "gross_profit", "ebitda", "operating_profit", "operating_margin"]
        comparison = annual[lines].rename(columns=LABELS | {"scenario": "Scenario"})
        comparison["Operating Margin"] *= 100
        show_table(comparison, "scenario_annual", money_columns=[LABELS[key] for key in lines[1:-1]],
                   percent_columns=["Operating Margin"])
        with st.expander("Assumptions by scenario"):
            readable = assumptions_table.assign(Component=assumptions_table["component"].map(LABELS))
            show_table(readable.drop(columns="component").set_index("Component").mul(100).reset_index(),
                       "scenario_preset_assumptions", percent_columns=list(assumptions))
    with stress:
        sensitivity = scenario_sensitivity(baseline, rates, behavior, currency)
    with planning:
        targets = scenario_targets(selected, behavior, currency)

    st.subheader("Scenario data downloads")
    for column, (label, frame, filename) in zip(st.columns(5), [
        ("Monthly scenario", selected.monthly, "monthly"),
        ("Annual scenario P&L", annual, "annual"),
        ("Scenario assumptions", assumptions_table.melt(id_vars="component", var_name="scenario",
            value_name="adjustment_ratio").assign(**meta), "assumptions"),
        ("Sensitivity results", sensitivity.assign(**meta, scenario=title), "sensitivity"),
        ("Target results", targets.assign(**meta, scenario=title), "targets"),
    ]):
        with column:
            st.download_button(label, csv_bytes(frame), f"scenario-{filename}-{meta['company_code']}.csv",
                               mime="text/csv", on_click="ignore")


def main():
    st.set_page_config(page_title="Financial Performance & Forecasting Engine",
                       page_icon="📊", layout="wide")
    st.markdown("""
        <style>
        .block-container { max-width: 1540px; padding-top: 1.15rem; }
        [data-testid="stMetric"] { background: #f6f9fd; }
        [data-testid="stMetricValue"] { font-size: clamp(1.05rem, 1.65vw, 1.65rem); }
        [data-testid="stAppDeployButton"] { display: none; }
        [data-testid="stMarkdownContainer"] hr { margin: 0.75rem 0 1rem; }
        h1 { letter-spacing: -0.035em; }
        .block-container h1 { padding-bottom: 0.15rem; }
        .block-container h2 { padding-top: 0.25rem; }
        </style>
        """, unsafe_allow_html=True)
    st.sidebar.header("Financial intelligence")
    page = st.sidebar.radio("Navigation", PAGES, key="page")
    st.sidebar.divider()
    try:
        versions = source_versions()
        facts = load_dashboard_facts(versions)
    except (OSError, ValueError, KeyError):
        st.error("Financial data could not be loaded. Check that the seven required source CSVs are present and valid.")
        return
    if facts.empty:
        st.error("The financial source files contain no reportable records.")
        return
    companies = facts.drop_duplicates("company_code").set_index("company_code")
    company = st.sidebar.selectbox(
        "Company code", sorted(companies.index), key="company",
        format_func=lambda code: f"{code} · {COUNTRIES.get(companies.at[code, 'country'], companies.at[code, 'country'])}",
    )
    company_facts = facts.loc[facts["company_code"].eq(company)]
    currencies = company_facts["currency"].unique()
    if len(currencies) != 1:
        st.error("The selected company requires one reporting currency.")
        return
    currency = currencies[0]
    if page in PAGES[3:]:
        st.title("Financial Performance & Forecasting Engine")
        st.caption("Externally sourced synthetic SAP-structured financial data.")
        st.header(page)
        country = companies.at[company, "country"]
        st.caption(f"{COUNTRIES.get(country, country)} / {company} · {currency}")
        st.sidebar.caption("The forecast uses a fixed origin at the FY2025 close.")
        try:
            result = load_forecast_result(versions, company)
        except ValueError as error:
            st.error(str(error))
            return
        if page == PAGES[3]:
            forecast_page(result, currency)
        else:
            scenario_page(result, currency)
        return
    year = st.sidebar.selectbox("Fiscal year", sorted(company_facts["fiscal_year"].unique(), reverse=True),
                                key="year")
    months, period_label = select_window()
    current = "Actual"
    if page == PAGES[2]:
        current = st.sidebar.selectbox("Compare", ["Actual", "Rolling Forecast"], key="cost_subject")
    if current == "Rolling Forecast":
        comparison = st.sidebar.selectbox("Comparison", ["Budget"], disabled=True, key="cost_baseline")
    else:
        comparison = st.sidebar.selectbox("Comparison", SCENARIOS[1:], key="comparison")
    history = filtered_scope(facts, company, months)
    unfiltered_count = len(history)
    if page != PAGES[0]:
        history = organization_filters(history)
    scope = history.loc[history["fiscal_year"].eq(year)]

    st.title("Financial Performance & Forecasting Engine")
    st.markdown("**Management Intelligence & Decision Support**")
    st.caption("Externally sourced synthetic SAP-structured financial data. Results do not represent actual company performance.")
    st.header(page)
    country = companies.at[company, "country"]
    st.caption(f"{COUNTRIES.get(country, country)} / {company}  ·  FY {year}  ·  {period_label}  ·  {currency}")
    if scope.empty:
        st.info("No financial records match the selected filters.")
        return
    export_tag = f"{company}-{year}-{months[0]:02d}-{months[-1]:02d}-{currency}"
    if page == PAGES[0]:
        executive_overview(scope, history, comparison, currency, months)
    elif page == PAGES[1]:
        if len(history) < unfiltered_count:
            st.warning("Filtered profit and margins describe the selected postings only. "
                       "Revenue or costs outside the selection are excluded.")
        financial_performance(scope, history, year, comparison, currency, export_tag, period_label)
    else:
        cost_analysis(scope, current, comparison, currency, export_tag, period_label)
    st.divider()
    st.caption("EBITDA and operating profit use the available account categories. Filtered results include only "
               "postings in the selection. December includes closing adjustments. "
               "The supplied Rolling Forecast is a planning comparator.")


if __name__ == "__main__":
    main()
