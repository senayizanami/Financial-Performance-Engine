
"""
Data Loading and Validation Layer
Financial Performance & Forecasting Engine

Loads and standardizes external SAP-structured financial data.
"""

from pathlib import Path

import pandas as pd


# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent / "data"

REQUIRED_FILES = {
    "actuals": "acdoca_universal_journal.csv",
    "plans": "plan_versions.csv",
    "company": "dim_company_code.csv",
    "cost_center": "dim_cost_center.csv",
    "cost_center_group": "dim_cost_center_group.csv",
    "gl_account": "dim_gl_account.csv",
    "profit_center": "dim_profit_center.csv",
}

ID_COLUMNS = [
    "BUKRS", "RBUKRS", "HKONT", "RACCT",
    "KOSTL", "RCNTR", "PRCTR", "KOSTL_GROUP",
    "BELNR", "STBLG", "DOCLN"
]


# --------------------------------------------------
# File loading
# --------------------------------------------------

def load_csv(filename):
    """Load a CSV while preserving SAP identifiers."""

    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    columns = pd.read_csv(path, nrows=0).columns

    dtype_map = {
        col: "string"
        for col in ID_COLUMNS
        if col in columns
    }

    return pd.read_csv(
        path,
        dtype=dtype_map,
        low_memory=False
    )


def load_raw_data():
    """Load all required fact and dimension tables."""

    return {
        name: load_csv(filename)
        for name, filename in REQUIRED_FILES.items()
    }


# --------------------------------------------------
# Validation
# --------------------------------------------------

def validate_columns(df, required_columns, name):
    """Check that required columns exist."""

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(
            f"{name}: missing columns {sorted(missing)}"
        )


def validate_unique_keys(df, keys, name):
    """Prevent duplicate dimension keys."""

    if df[keys].isna().any().any():
        raise ValueError(
            f"{name}: missing values in key columns"
        )

    if df.duplicated(subset=keys).any():
        raise ValueError(
            f"{name}: duplicate keys detected: {keys}"
        )


def safe_merge(left, right, keys, name):
    """Enrich facts without multiplying records."""

    validate_unique_keys(right, keys, name)

    original_rows = len(left)

    result = left.merge(
        right,
        on=keys,
        how="left",
        validate="many_to_one"
    )

    if len(result) != original_rows:
        raise ValueError(
            f"{name}: unexpected row count after merge"
        )

    return result


# --------------------------------------------------
# Dimension tables
# --------------------------------------------------

def prepare_dimensions(raw):

    company = raw["company"].rename(columns={
        "BUKRS": "company_code",
        "LAND1": "country",
        "WAERS": "company_currency",
        "BUTXT": "company_name",
    })

    gl_account = raw["gl_account"].rename(columns={
        "HKONT": "gl_account",
        "TXT50": "account_name",
        "CATEGORY": "account_category",
        "NORMAL_SIDE": "normal_side",
        "SEASONALITY": "seasonality",
        "PL_RATIO": "pl_ratio",
    })

    cost_center = raw["cost_center"].rename(columns={
        "BUKRS": "company_code",
        "KOSTL": "cost_center",
        "KOSTL_GROUP": "cost_center_group",
        "CC_TYPE": "cost_center_type",
        "PRCTR": "assigned_profit_center",
        "KTEXT": "cost_center_name",
    })

    cost_center_group = raw[
        "cost_center_group"
    ].rename(columns={
        "BUKRS": "company_code",
        "KOSTL_GROUP": "cost_center_group",
        "GROUP_TXT": "cost_center_group_name",
    })

    profit_center = raw["profit_center"].rename(columns={
        "BUKRS": "company_code",
        "PRCTR": "profit_center",
        "PTEXT": "profit_center_name",
    })

    cost_center = safe_merge(
        cost_center,
        cost_center_group,
        ["company_code", "cost_center_group"],
        "Cost center groups"
    )

    return {
        "company": company,
        "gl_account": gl_account,
        "cost_center": cost_center,
        "profit_center": profit_center,
    }


# --------------------------------------------------
# Actuals
# --------------------------------------------------

def prepare_actuals(df):

    validate_columns(
        df,
        [
            "RLDNR", "RBUKRS", "GJAHR", "POPER",
            "BELNR", "DOCLN", "RACCT", "RCNTR",
            "PRCTR", "HSL", "WSL", "RWCUR",
            "BUDAT", "DRCRK"
        ],
        "Actuals"
    )

    actuals = df.rename(columns={
        "RLDNR": "ledger",
        "RBUKRS": "company_code",
        "GJAHR": "fiscal_year",
        "POPER": "fiscal_period",
        "BELNR": "document_number",
        "DOCLN": "line_item",
        "RACCT": "gl_account",
        "RCNTR": "cost_center",
        "PRCTR": "profit_center",
        "HSL": "amount_local_signed",
        "WSL": "amount_transaction_signed",
        "RWCUR": "transaction_currency",
        "BUDAT": "posting_date",
        "DRCRK": "debit_credit",
        "STBLG": "reversal_document",
    }).copy()

    actuals["posting_date"] = pd.to_datetime(
        actuals["posting_date"],
        errors="raise"
    )

    actuals["scenario"] = "Actual"
    actuals["version"] = 0

    validate_unique_keys(
        actuals,
        [
            "ledger", "company_code", "fiscal_year",
            "document_number", "line_item"
        ],
        "Actual journal entries"
    )

    return actuals


# --------------------------------------------------
# Planning data
# --------------------------------------------------

def prepare_plans(df):

    validate_columns(
        df,
        [
            "BUKRS", "GJAHR", "MONAT", "VERSION",
            "VERSION_TXT", "KOSTL", "PRCTR",
            "HKONT", "CATEGORY", "WAERS", "DMBTR"
        ],
        "Planning data"
    )

    plans = df.rename(columns={
        "BUKRS": "company_code",
        "GJAHR": "fiscal_year",
        "MONAT": "fiscal_period",
        "VERSION": "version",
        "VERSION_TXT": "scenario",
        "KOSTL": "cost_center",
        "PRCTR": "profit_center",
        "HKONT": "gl_account",
        "CATEGORY": "source_account_category",
        "WAERS": "plan_currency",
        "DMBTR": "amount_plan_raw",
    }).copy()

    return plans


# --------------------------------------------------
# Data enrichment
# --------------------------------------------------

def enrich_financial_data(df, dimensions):

    result = safe_merge(
        df,
        dimensions["company"],
        ["company_code"],
        "Company codes"
    )

    result = safe_merge(
        result,
        dimensions["gl_account"],
        ["gl_account"],
        "GL accounts"
    )

    result = safe_merge(
        result,
        dimensions["cost_center"],
        ["company_code", "cost_center"],
        "Cost centers"
    )

    result = safe_merge(
        result,
        dimensions["profit_center"],
        ["company_code", "profit_center"],
        "Profit centers"
    )

    for column in ["company_name", "account_category"]:
        if result[column].isna().any():
            raise ValueError(
                f"Unmapped master data: {column}"
            )

    return result


# --------------------------------------------------
# Main loading function
# --------------------------------------------------

def load_financial_data():
    """Return validated and enriched financial tables."""

    raw = load_raw_data()

    dimensions = prepare_dimensions(raw)

    actuals = enrich_financial_data(
        prepare_actuals(raw["actuals"]),
        dimensions
    )

    plans = enrich_financial_data(
        prepare_plans(raw["plans"]),
        dimensions
    )

    return {
        "actuals": actuals,
        "plans": plans,
        "dimensions": dimensions,
    }


# --------------------------------------------------
# Diagnostic report
# --------------------------------------------------

def print_data_summary(data):

    actuals = data["actuals"]
    plans = data["plans"]
    dimensions = data["dimensions"]

    print("=" * 65)
    print("FINANCIAL PERFORMANCE & FORECASTING ENGINE")
    print("DATA LOADING AND VALIDATION")
    print("=" * 65)

    print(f"\nActual records: {len(actuals):,}")
    print(f"Planning records: {len(plans):,}")

    print("\nCOMPANY CODES:")
    print(dimensions["company"].to_string(index=False))

    print("\nGL ACCOUNT CLASSIFICATION:")
    print(
        dimensions["gl_account"][
            [
                "gl_account",
                "account_name",
                "account_category",
                "normal_side"
            ]
        ].to_string(index=False)
    )

    print("\nACTUALS BY FISCAL YEAR:")
    print(
        actuals.groupby("fiscal_year").size()
        .to_string()
    )

    print("\nACTUALS BY LEDGER:")
    print(actuals["ledger"].value_counts().to_string())

    print("\nPLAN VERSIONS:")
    print(
        plans.groupby(["version", "scenario"])
        .size().to_string()
    )

    print("\nACTUAL AMOUNTS BY CATEGORY AND CURRENCY:")
    print(
        actuals.groupby(
            ["company_currency", "account_category"]
        )["amount_local_signed"].agg(
            ["count", "min", "max", "sum"]
        ).to_string()
    )

    print("\nPLAN AMOUNTS BY CATEGORY AND CURRENCY:")
    print(
        plans.groupby(
            ["plan_currency", "scenario", "account_category"]
        )["amount_plan_raw"].agg(
            ["count", "min", "max", "sum"]
        ).to_string()
    )

    print("\nPLAN CATEGORY MISMATCHES:")
    print(
        (
            plans["source_account_category"]
            != plans["account_category"]
        ).sum()
    )

    print("\nPLAN CURRENCY MISMATCHES:")
    print(
        (
            plans["plan_currency"]
            != plans["company_currency"]
        ).sum()
    )

    print("\nUNMAPPED ACTUAL COST CENTERS:")
    print(
        (
            actuals["cost_center"].notna()
            & actuals["cost_center_name"].isna()
        ).sum()
    )

    print("\nUNMAPPED PLAN COST CENTERS:")
    print(
        (
            plans["cost_center"].notna()
            & plans["cost_center_name"].isna()
        ).sum()
    )

    print("\nUNMAPPED PROFIT CENTERS:")
    print(
        "Actuals:",
        actuals["profit_center_name"].isna().sum()
    )
    print(
        "Plans:",
        plans["profit_center_name"].isna().sum()
    )

    print("\nDATA LOADING COMPLETED SUCCESSFULLY.")
    print("=" * 65)


if __name__ == "__main__":
    financial_data = load_financial_data()
    print_data_summary(financial_data)
