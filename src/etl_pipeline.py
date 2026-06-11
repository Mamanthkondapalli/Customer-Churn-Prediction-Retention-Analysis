"""
etl_pipeline.py
---------------
Full ETL pipeline for the Business Intelligence Pipeline project.

Steps:
  1. Extract  – read raw CSVs from data/raw/
  2. Transform – validate, clean, enrich
  3. Load      – write to SQLite DB + cleaned CSVs in data/processed/

Run: python src/etl_pipeline.py
"""

import os
import sqlite3
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
pd.options.mode.chained_assignment = None

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
DB_PATH = ROOT / "data" / "bi_database.db"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# ===========================================================================
# EXTRACT
# ===========================================================================
def extract() -> dict[str, pd.DataFrame]:
    print("\n" + "=" * 60)
    print("EXTRACT")
    print("=" * 60)

    tables = {
        "dim_customers": RAW_DIR / "dim_customers.csv",
        "dim_products": RAW_DIR / "dim_products.csv",
        "dim_channels": RAW_DIR / "dim_channels.csv",
        "dim_date": RAW_DIR / "dim_date.csv",
        "fact_transactions": RAW_DIR / "fact_transactions.csv",
    }

    dfs: dict[str, pd.DataFrame] = {}
    for name, path in tables.items():
        if not path.exists():
            raise FileNotFoundError(
                f"Raw file not found: {path}\n"
                "Run 'python src/generate_data.py' first."
            )
        df = pd.read_csv(path, low_memory=False)
        print(f"  Loaded {name}: {len(df):,} rows, {len(df.columns)} columns")
        dfs[name] = df

    return dfs


# ===========================================================================
# TRANSFORM
# ===========================================================================
def _parse_dates(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def _coerce_numeric(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _clip_outliers(df: pd.DataFrame, col: str, low_q: float = 0.001, high_q: float = 0.999) -> pd.DataFrame:
    if col not in df.columns:
        return df
    lo = df[col].quantile(low_q)
    hi = df[col].quantile(high_q)
    original_count = len(df)
    clipped = df[col].clip(lower=lo, upper=hi)
    n_clipped = (df[col] != clipped).sum()
    if n_clipped > 0:
        print(f"    Clipped {n_clipped} outliers in '{col}' to [{lo:.2f}, {hi:.2f}]")
    df[col] = clipped
    return df


def transform(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    print("\n" + "=" * 60)
    print("TRANSFORM")
    print("=" * 60)

    quarantine_rows: list[dict] = []

    # -----------------------------------------------------------------------
    # dim_customers
    # -----------------------------------------------------------------------
    print("\n  [dim_customers]")
    cust = raw["dim_customers"].copy()

    cust = _parse_dates(cust, ["signup_date"])
    cust = _coerce_numeric(cust, [])

    # Key fields that must not be null
    key_fields_cust = ["customer_id", "signup_date", "email"]
    null_mask_cust = cust[key_fields_cust].isnull().any(axis=1)
    if null_mask_cust.sum() > 0:
        bad = cust[null_mask_cust].copy()
        bad["table"] = "dim_customers"
        bad["reason"] = "null in key field(s): " + key_fields_cust.__str__()
        quarantine_rows.append(bad)
        print(f"    Quarantined {null_mask_cust.sum()} rows with null key fields")
    cust = cust[~null_mask_cust].reset_index(drop=True)

    # Normalise text columns
    for col in ["country", "channel_acquisition", "customer_segment", "age_group"]:
        if col in cust.columns:
            cust[col] = cust[col].str.strip()

    print(f"    Clean rows: {len(cust):,}")

    # -----------------------------------------------------------------------
    # dim_products
    # -----------------------------------------------------------------------
    print("\n  [dim_products]")
    prod = raw["dim_products"].copy()

    prod = _coerce_numeric(prod, ["unit_price", "cost_price"])
    prod = _clip_outliers(prod, "unit_price")
    prod = _clip_outliers(prod, "cost_price")

    key_fields_prod = ["product_id", "unit_price"]
    null_mask_prod = prod[key_fields_prod].isnull().any(axis=1)
    if null_mask_prod.sum() > 0:
        bad = prod[null_mask_prod].copy()
        bad["table"] = "dim_products"
        bad["reason"] = "null in key field(s)"
        quarantine_rows.append(bad)
    prod = prod[~null_mask_prod].reset_index(drop=True)

    # Ensure is_subscription is boolean-compatible
    if "is_subscription" in prod.columns:
        prod["is_subscription"] = prod["is_subscription"].astype(str).str.lower().map(
            {"true": 1, "false": 0, "1": 1, "0": 0}
        ).fillna(0).astype(int)

    print(f"    Clean rows: {len(prod):,}")

    # -----------------------------------------------------------------------
    # dim_channels
    # -----------------------------------------------------------------------
    print("\n  [dim_channels]")
    chan = raw["dim_channels"].copy()
    chan = _coerce_numeric(chan, ["cost_per_acquisition"])
    print(f"    Clean rows: {len(chan):,}")

    # -----------------------------------------------------------------------
    # dim_date
    # -----------------------------------------------------------------------
    print("\n  [dim_date]")
    ddate = raw["dim_date"].copy()
    ddate = _parse_dates(ddate, ["date"])
    ddate = _coerce_numeric(ddate, ["year", "quarter", "month", "week_of_year", "day_of_week"])

    # Boolean columns
    for col in ["is_weekend", "is_holiday"]:
        if col in ddate.columns:
            ddate[col] = ddate[col].astype(str).str.lower().map(
                {"true": 1, "false": 0, "1": 1, "0": 0}
            ).fillna(0).astype(int)

    print(f"    Clean rows: {len(ddate):,}")

    # -----------------------------------------------------------------------
    # fact_transactions
    # -----------------------------------------------------------------------
    print("\n  [fact_transactions]")
    txn = raw["fact_transactions"].copy()

    # Parse dates
    txn = _parse_dates(txn, ["transaction_date"])

    # Coerce numeric columns
    numeric_cols = [
        "quantity", "unit_price", "discount_pct",
        "gross_revenue", "net_revenue",
        "cost_of_goods", "gross_profit", "profit_margin",
    ]
    txn = _coerce_numeric(txn, numeric_cols)

    # Clip outliers on revenue-related columns
    for col in ["unit_price", "gross_revenue", "net_revenue", "cost_of_goods"]:
        txn = _clip_outliers(txn, col)

    # Quarantine: null in key fields
    key_fields_txn = ["transaction_id", "customer_id", "product_id", "channel_id", "transaction_date"]
    null_mask_txn = txn[key_fields_txn].isnull().any(axis=1)
    if null_mask_txn.sum() > 0:
        bad = txn[null_mask_txn].copy()
        bad["table"] = "fact_transactions"
        bad["reason"] = "null in key field(s)"
        quarantine_rows.append(bad)
        print(f"    Quarantined {null_mask_txn.sum()} rows with null key fields")
    txn = txn[~null_mask_txn].reset_index(drop=True)

    # Referential integrity checks
    valid_cust = set(cust["customer_id"])
    valid_prod = set(prod["product_id"])
    valid_chan = set(chan["channel_id"])

    bad_cust = ~txn["customer_id"].isin(valid_cust)
    bad_prod = ~txn["product_id"].isin(valid_prod)
    bad_chan = ~txn["channel_id"].isin(valid_chan)
    bad_ref = bad_cust | bad_prod | bad_chan

    if bad_ref.sum() > 0:
        bad = txn[bad_ref].copy()
        bad["table"] = "fact_transactions"
        bad["reason"] = (
            "orphan FK: "
            + bad_cust[bad_ref].map(lambda x: "customer_id " if x else "").astype(str)
            + bad_prod[bad_ref].map(lambda x: "product_id " if x else "").astype(str)
            + bad_chan[bad_ref].map(lambda x: "channel_id" if x else "").astype(str)
        )
        quarantine_rows.append(bad)
        print(f"    Quarantined {bad_ref.sum()} rows with orphan foreign keys")
    txn = txn[~bad_ref].reset_index(drop=True)

    # Derived: customer_age_days
    # Join signup_date onto transactions
    signup_map = cust.set_index("customer_id")["signup_date"]
    txn["signup_date"] = txn["customer_id"].map(signup_map)
    txn["customer_age_days"] = (txn["transaction_date"] - txn["signup_date"]).dt.days.clip(lower=0)
    txn.drop(columns=["signup_date"], inplace=True)

    # Derived: year_month
    txn["year_month"] = txn["transaction_date"].dt.to_period("M").astype(str)

    # Derived: ltv_to_date (running cumulative net_revenue per customer, completed only)
    txn_sorted = txn.sort_values(["customer_id", "transaction_date", "transaction_id"]).copy()
    completed_mask = txn_sorted["transaction_status"] == "completed"

    txn_sorted["ltv_to_date"] = np.nan
    txn_sorted.loc[completed_mask, "ltv_to_date"] = (
        txn_sorted.loc[completed_mask]
        .groupby("customer_id")["net_revenue"]
        .cumsum()
    )
    # Forward-fill ltv_to_date within each customer (non-completed rows inherit last known LTV)
    txn_sorted["ltv_to_date"] = (
        txn_sorted.groupby("customer_id")["ltv_to_date"]
        .transform(lambda s: s.ffill().fillna(0))
    )
    txn = txn_sorted.reset_index(drop=True)

    # Ensure is_first_purchase is int (0/1)
    if "is_first_purchase" in txn.columns:
        txn["is_first_purchase"] = (
            txn["is_first_purchase"].astype(str).str.lower().map(
                {"true": 1, "false": 0, "1": 1, "0": 0}
            ).fillna(0).astype(int)
        )

    print(f"    Clean rows: {len(txn):,}")

    # -----------------------------------------------------------------------
    # Build quarantine log
    # -----------------------------------------------------------------------
    if quarantine_rows:
        quarantine_df = pd.concat(quarantine_rows, ignore_index=True)
    else:
        quarantine_df = pd.DataFrame(columns=["table", "reason"])
    print(f"\n  Total quarantined rows: {len(quarantine_df):,}")

    cleaned = {
        "dim_customers": cust,
        "dim_products": prod,
        "dim_channels": chan,
        "dim_date": ddate,
        "fact_transactions": txn,
    }
    return cleaned, quarantine_df


# ===========================================================================
# LOAD
# ===========================================================================
DDL = {
    "dim_customers": """
        CREATE TABLE IF NOT EXISTS dim_customers (
            customer_id         TEXT PRIMARY KEY,
            first_name          TEXT,
            last_name           TEXT,
            email               TEXT,
            signup_date         TEXT,
            country             TEXT,
            channel_acquisition TEXT,
            customer_segment    TEXT,
            age_group           TEXT
        )
    """,
    "dim_products": """
        CREATE TABLE IF NOT EXISTS dim_products (
            product_id      TEXT PRIMARY KEY,
            product_name    TEXT,
            category        TEXT,
            unit_price      REAL,
            cost_price      REAL,
            is_subscription INTEGER
        )
    """,
    "dim_channels": """
        CREATE TABLE IF NOT EXISTS dim_channels (
            channel_id           TEXT PRIMARY KEY,
            channel_name         TEXT,
            channel_type         TEXT,
            cost_per_acquisition REAL
        )
    """,
    "dim_date": """
        CREATE TABLE IF NOT EXISTS dim_date (
            date         TEXT PRIMARY KEY,
            year         INTEGER,
            quarter      INTEGER,
            month        INTEGER,
            month_name   TEXT,
            week_of_year INTEGER,
            day_of_week  INTEGER,
            day_name     TEXT,
            is_weekend   INTEGER,
            is_holiday   INTEGER
        )
    """,
    "fact_transactions": """
        CREATE TABLE IF NOT EXISTS fact_transactions (
            transaction_id     TEXT PRIMARY KEY,
            customer_id        TEXT REFERENCES dim_customers(customer_id),
            product_id         TEXT REFERENCES dim_products(product_id),
            channel_id         TEXT REFERENCES dim_channels(channel_id),
            transaction_date   TEXT,
            quantity           INTEGER,
            unit_price         REAL,
            discount_pct       REAL,
            gross_revenue      REAL,
            net_revenue        REAL,
            transaction_status TEXT,
            is_first_purchase  INTEGER,
            cost_of_goods      REAL,
            gross_profit       REAL,
            profit_margin      REAL,
            customer_age_days  INTEGER,
            year_month         TEXT,
            ltv_to_date        REAL
        )
    """,
}

# Load order respects FK dependencies
LOAD_ORDER = ["dim_customers", "dim_products", "dim_channels", "dim_date", "fact_transactions"]


def _df_to_sqlite(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    """Insert all rows of df into table using executemany for speed."""
    cursor = conn.cursor()

    # Drop existing data so we can reload cleanly
    cursor.execute(f"DELETE FROM {table}")

    # Convert DataFrame to list of tuples in column order
    # Read actual column order from CREATE TABLE statement
    cursor.execute(f"PRAGMA table_info({table})")
    col_info = cursor.fetchall()
    db_cols = [row[1] for row in col_info]

    # Only include columns that exist in both df and db schema
    common_cols = [c for c in db_cols if c in df.columns]
    data = df[common_cols].copy()

    # Convert datetime/Timestamp columns to strings
    for col in data.select_dtypes(include=["datetime64[ns]", "datetime64[ns, UTC]"]).columns:
        data[col] = data[col].dt.strftime("%Y-%m-%d")

    # Convert Period columns to string
    for col in data.columns:
        if hasattr(data[col], "dt") and hasattr(data[col].dt, "strftime"):
            pass  # already handled above
        elif str(data[col].dtype) == "period[M]":
            data[col] = data[col].astype(str)

    placeholders = ", ".join(["?"] * len(common_cols))
    sql = f"INSERT INTO {table} ({', '.join(common_cols)}) VALUES ({placeholders})"

    # Replace NaN/NaT with None for SQLite
    records = [
        tuple(None if (isinstance(v, float) and np.isnan(v)) else v for v in row)
        for row in data.itertuples(index=False, name=None)
    ]
    cursor.executemany(sql, records)
    conn.commit()
    print(f"    Loaded {len(records):,} rows into '{table}'")


def load(
    cleaned: dict[str, pd.DataFrame],
    quarantine_df: pd.DataFrame,
) -> None:
    print("\n" + "=" * 60)
    print("LOAD")
    print("=" * 60)

    # -----------------------------------------------------------------------
    # SQLite
    # -----------------------------------------------------------------------
    print(f"\n  Connecting to SQLite: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    # Create tables
    for table in LOAD_ORDER:
        conn.execute(DDL[table])
    conn.commit()
    print("  Schema created / verified.")

    # Delete in reverse FK order so constraints are not violated
    print("\n  Clearing existing data...")
    for table in reversed(LOAD_ORDER):
        conn.execute(f"DELETE FROM {table}")
    conn.commit()

    # Insert data
    print("  Inserting data...")
    for table in LOAD_ORDER:
        _df_to_sqlite(conn, table, cleaned[table])

    conn.close()
    print(f"\n  SQLite database saved to: {DB_PATH}")

    # -----------------------------------------------------------------------
    # Cleaned CSVs
    # -----------------------------------------------------------------------
    print("\n  Writing cleaned CSVs to data/processed/...")
    for name, df in cleaned.items():
        out_path = PROCESSED_DIR / f"{name}.csv"
        # Format date columns as strings before export
        export_df = df.copy()
        for col in export_df.select_dtypes(include=["datetime64[ns]"]).columns:
            export_df[col] = export_df[col].dt.strftime("%Y-%m-%d")
        export_df.to_csv(out_path, index=False)
        print(f"    Written {out_path.name}: {len(export_df):,} rows")

    # Quarantine log
    q_path = PROCESSED_DIR / "quarantine_log.csv"
    quarantine_df.to_csv(q_path, index=False)
    print(f"    Written quarantine_log.csv: {len(quarantine_df):,} rows")


# ===========================================================================
# VALIDATION REPORT
# ===========================================================================
def validation_report(cleaned: dict[str, pd.DataFrame], quarantine_df: pd.DataFrame) -> None:
    print("\n" + "=" * 60)
    print("VALIDATION REPORT")
    print("=" * 60)

    print("\n  Row counts per table:")
    for name, df in cleaned.items():
        print(f"    {name:<25} {len(df):>10,}")

    txn = cleaned["fact_transactions"]
    completed = txn[txn["transaction_status"] == "completed"]
    total_rev = completed["net_revenue"].sum()
    print(f"\n  Total completed net_revenue : ${total_rev:>15,.2f}")

    date_min = txn["transaction_date"].min()
    date_max = txn["transaction_date"].max()
    print(f"  Transaction date range      : {date_min} → {date_max}")

    print(f"\n  Quarantine count            : {len(quarantine_df):>10,}")
    if len(quarantine_df) > 0 and "table" in quarantine_df.columns:
        by_table = quarantine_df.groupby("table").size()
        for tbl, cnt in by_table.items():
            print(f"    {tbl:<25} {cnt:>10,} quarantined")

    print(f"\n  Customers in transactions   : {txn['customer_id'].nunique():>10,}")
    print(f"  Products in transactions    : {txn['product_id'].nunique():>10,}")
    print(f"  Transaction statuses:")
    for status, cnt in txn["transaction_status"].value_counts().items():
        pct = cnt / len(txn) * 100
        print(f"    {status:<25} {cnt:>10,}  ({pct:.1f}%)")

    print(f"\n  LTV stats (completed customers):")
    ltv_summary = (
        txn[txn["transaction_status"] == "completed"]
        .groupby("customer_id")["ltv_to_date"]
        .max()
    )
    print(f"    Mean LTV  : ${ltv_summary.mean():>10,.2f}")
    print(f"    Median LTV: ${ltv_summary.median():>10,.2f}")
    print(f"    Max LTV   : ${ltv_summary.max():>10,.2f}")

    print("\n" + "=" * 60)
    print("ETL pipeline complete.")
    print("=" * 60)


# ===========================================================================
# MAIN
# ===========================================================================
def main():
    print("=" * 60)
    print("ETL Pipeline")
    print("=" * 60)

    raw = extract()
    cleaned, quarantine_df = transform(raw)
    load(cleaned, quarantine_df)
    validation_report(cleaned, quarantine_df)


if __name__ == "__main__":
    main()
