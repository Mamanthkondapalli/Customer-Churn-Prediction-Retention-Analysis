"""
analytics.py
------------
Business Intelligence Pipeline — Analytics Runner

Connects to data/bi_database.db, executes all key analytical SQL queries,
exports results to data/processed/ as CSVs, generates chart PNGs in
reports/figures/, and writes a KPI summary to reports/kpi_summary.txt.

Usage:
    python src/analytics.py

Requires that data/bi_database.db has already been populated by etl_pipeline.py.
"""

import matplotlib
matplotlib.use("Agg")

import os
import sqlite3
import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "bi_database.db"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
FIGURES_DIR = BASE_DIR / "reports" / "figures"
KPI_TXT = BASE_DIR / "reports" / "kpi_summary.txt"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Seaborn / matplotlib global style
# ---------------------------------------------------------------------------

sns.set_theme(style="whitegrid", palette="muted", font_scale=1.1)
plt.rcParams.update({"figure.dpi": 150, "figure.autolayout": True})


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def get_connection() -> sqlite3.Connection:
    """Return a read-only SQLite connection to the BI database."""
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found at {DB_PATH}. "
            "Run src/etl_pipeline.py first to build the database."
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def run_query(conn: sqlite3.Connection, sql: str) -> pd.DataFrame:
    """Execute *sql* and return a DataFrame."""
    return pd.read_sql_query(textwrap.dedent(sql), conn)


def save_csv(df: pd.DataFrame, name: str) -> Path:
    """Write *df* to data/processed/analytics_{name}.csv."""
    path = PROCESSED_DIR / f"analytics_{name}.csv"
    df.to_csv(path, index=False)
    print(f"  [CSV] Saved {path.name}  ({len(df):,} rows)")
    return path


# ===========================================================================
# 1. Monthly Revenue Trend  (with MoM growth %)
# ===========================================================================

MONTHLY_REVENUE_SQL = """
    WITH base AS (
        SELECT
            year_month,
            SUM(net_revenue)            AS revenue,
            COUNT(transaction_id)       AS orders,
            COUNT(DISTINCT customer_id) AS active_customers
        FROM fact_transactions
        WHERE transaction_status = 'completed'
        GROUP BY year_month
    )
    SELECT
        year_month,
        revenue,
        orders,
        active_customers,
        LAG(revenue) OVER (ORDER BY year_month) AS prior_month_revenue,
        CASE
            WHEN LAG(revenue) OVER (ORDER BY year_month) IS NULL
                 OR LAG(revenue) OVER (ORDER BY year_month) = 0
            THEN NULL
            ELSE ROUND(
                (revenue - LAG(revenue) OVER (ORDER BY year_month))
                * 100.0 / LAG(revenue) OVER (ORDER BY year_month),
                2
            )
        END AS mom_growth_pct
    FROM base
    ORDER BY year_month
"""


def query_monthly_revenue(conn: sqlite3.Connection) -> pd.DataFrame:
    df = run_query(conn, MONTHLY_REVENUE_SQL)
    df["year_month"] = pd.to_datetime(df["year_month"] + "-01")
    return df


# ===========================================================================
# 2. Revenue by Category
# ===========================================================================

CATEGORY_SQL = """
    SELECT
        p.category,
        SUM(f.net_revenue)              AS revenue,
        SUM(f.gross_profit)             AS gross_profit,
        COUNT(f.transaction_id)         AS orders,
        ROUND(
            SUM(f.gross_profit) * 100.0 / NULLIF(SUM(f.net_revenue), 0),
            2
        )                               AS profit_margin_pct
    FROM fact_transactions f
    JOIN dim_products p ON p.product_id = f.product_id
    WHERE f.transaction_status = 'completed'
    GROUP BY p.category
    ORDER BY revenue DESC
"""


def query_category_revenue(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, CATEGORY_SQL)


# ===========================================================================
# 3. RFM Segmentation
# ===========================================================================

RFM_SQL = """
    WITH max_date AS (
        SELECT MAX(transaction_date) AS ref_date
        FROM fact_transactions
        WHERE transaction_status = 'completed'
    ),
    rfm_raw AS (
        SELECT
            f.customer_id,
            CAST(
                julianday((SELECT ref_date FROM max_date))
                - julianday(MAX(f.transaction_date))
            AS INTEGER)                       AS recency_days,
            COUNT(f.transaction_id)           AS frequency,
            SUM(f.net_revenue)                AS monetary
        FROM fact_transactions f
        WHERE f.transaction_status = 'completed'
        GROUP BY f.customer_id
    ),
    rfm_scores AS (
        SELECT
            customer_id,
            recency_days,
            frequency,
            monetary,
            -- Lower recency = better → invert NTILE order
            NTILE(4) OVER (ORDER BY recency_days DESC) AS r_score,
            NTILE(4) OVER (ORDER BY frequency ASC)     AS f_score,
            NTILE(4) OVER (ORDER BY monetary ASC)      AS m_score
        FROM rfm_raw
    )
    SELECT
        customer_id,
        recency_days,
        frequency,
        ROUND(monetary, 2) AS monetary,
        r_score,
        f_score,
        m_score,
        (r_score + f_score + m_score) AS rfm_total,
        CASE
            WHEN (r_score + f_score + m_score) >= 10 THEN 'Champions'
            WHEN (r_score + f_score + m_score) >= 8  THEN 'Loyal Customers'
            WHEN (r_score + f_score + m_score) >= 6  THEN 'Potential Loyalists'
            WHEN (r_score + f_score + m_score) >= 5  THEN 'At Risk'
            WHEN (r_score + f_score + m_score) >= 3  THEN 'Hibernating'
            ELSE                                           'Lost'
        END AS rfm_segment
    FROM rfm_scores
    ORDER BY rfm_total DESC
"""


def query_rfm(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, RFM_SQL)


# ===========================================================================
# 4. Cohort Retention (first 6 months)
# ===========================================================================

COHORT_SQL = """
    WITH cohort_base AS (
        SELECT
            customer_id,
            MIN(year_month) AS cohort_month
        FROM fact_transactions
        WHERE transaction_status = 'completed'
        GROUP BY customer_id
    ),
    cohort_activity AS (
        SELECT
            cb.cohort_month,
            f.customer_id,
            f.year_month AS activity_month,
            -- months elapsed since cohort month (0 = acquisition month)
            (
                (CAST(SUBSTR(f.year_month, 1, 4) AS INTEGER) - CAST(SUBSTR(cb.cohort_month, 1, 4) AS INTEGER)) * 12
                + (CAST(SUBSTR(f.year_month, 6, 2) AS INTEGER) - CAST(SUBSTR(cb.cohort_month, 6, 2) AS INTEGER))
            ) AS months_since_cohort
        FROM fact_transactions f
        JOIN cohort_base cb ON cb.customer_id = f.customer_id
        WHERE f.transaction_status = 'completed'
          AND (
              (CAST(SUBSTR(f.year_month, 1, 4) AS INTEGER) - CAST(SUBSTR(cb.cohort_month, 1, 4) AS INTEGER)) * 12
              + (CAST(SUBSTR(f.year_month, 6, 2) AS INTEGER) - CAST(SUBSTR(cb.cohort_month, 6, 2) AS INTEGER))
          ) BETWEEN 0 AND 6
    ),
    cohort_sizes AS (
        SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_size
        FROM cohort_base
        GROUP BY cohort_month
    ),
    retention_counts AS (
        SELECT
            cohort_month,
            months_since_cohort,
            COUNT(DISTINCT customer_id) AS retained_customers
        FROM cohort_activity
        GROUP BY cohort_month, months_since_cohort
    )
    SELECT
        rc.cohort_month,
        cs.cohort_size,
        rc.months_since_cohort,
        rc.retained_customers,
        ROUND(rc.retained_customers * 100.0 / cs.cohort_size, 2) AS retention_rate_pct
    FROM retention_counts rc
    JOIN cohort_sizes cs ON cs.cohort_month = rc.cohort_month
    ORDER BY rc.cohort_month, rc.months_since_cohort
"""


def query_cohort_retention(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, COHORT_SQL)


# ===========================================================================
# 5. KPI Summary (latest month)
# ===========================================================================

KPI_SQL = """
    WITH latest_month AS (
        SELECT MAX(year_month) AS ym FROM fact_transactions
        WHERE transaction_status = 'completed'
    ),
    prior_month AS (
        SELECT
            year_month AS ym,
            SUM(net_revenue) AS revenue
        FROM fact_transactions
        WHERE transaction_status = 'completed'
          AND year_month = (
              SELECT
                  SUBSTR(ym, 1, 4) || '-' ||
                  CASE
                      WHEN CAST(SUBSTR(ym, 6, 2) AS INTEGER) - 1 < 10
                      THEN '0' || CAST(CAST(SUBSTR(ym, 6, 2) AS INTEGER) - 1 AS TEXT)
                      ELSE CAST(CAST(SUBSTR(ym, 6, 2) AS INTEGER) - 1 AS TEXT)
                  END
              FROM latest_month
          )
        GROUP BY year_month
    ),
    current_kpis AS (
        SELECT
            f.year_month,
            COUNT(DISTINCT f.customer_id)            AS mac,
            SUM(f.net_revenue)                       AS total_revenue,
            ROUND(SUM(f.net_revenue) * 1.0 / COUNT(DISTINCT f.customer_id), 2) AS arpu,
            ROUND(SUM(f.gross_profit) * 100.0 / NULLIF(SUM(f.net_revenue), 0), 2) AS gross_margin_pct,
            COUNT(f.transaction_id)                  AS total_orders,
            ROUND(SUM(f.net_revenue) * 1.0 / COUNT(f.transaction_id), 2) AS aov,
            COUNT(DISTINCT CASE WHEN f.is_first_purchase = 1 THEN f.customer_id END) AS new_customers
        FROM fact_transactions f
        WHERE f.transaction_status = 'completed'
          AND f.year_month = (SELECT ym FROM latest_month)
        GROUP BY f.year_month
    )
    SELECT
        c.*,
        p.revenue AS prior_month_revenue,
        CASE
            WHEN p.revenue IS NULL OR p.revenue = 0 THEN NULL
            ELSE ROUND((c.total_revenue - p.revenue) * 100.0 / p.revenue, 2)
        END AS mom_growth_pct
    FROM current_kpis c
    LEFT JOIN prior_month p ON 1=1
"""


def query_kpis(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, KPI_SQL)


# ===========================================================================
# Charts
# ===========================================================================

def chart_revenue_trend(df: pd.DataFrame) -> None:
    """Line chart of monthly net_revenue with MoM growth % on secondary axis."""
    fig, ax1 = plt.subplots(figsize=(13, 5))

    ax1.fill_between(df["year_month"], df["revenue"], alpha=0.15, color="#1f77b4")
    ax1.plot(df["year_month"], df["revenue"], color="#1f77b4",
             linewidth=2.2, marker="o", markersize=4, label="Net Revenue")
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Net Revenue ($)", color="#1f77b4")
    ax1.tick_params(axis="y", labelcolor="#1f77b4")
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))

    ax2 = ax1.twinx()
    mom_valid = df.dropna(subset=["mom_growth_pct"])
    bar_colors = ["#d62728" if v < 0 else "#2ca02c" for v in mom_valid["mom_growth_pct"]]
    ax2.bar(mom_valid["year_month"], mom_valid["mom_growth_pct"],
            color=bar_colors, alpha=0.35, width=20, label="MoM Growth %")
    ax2.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax2.set_ylabel("MoM Growth (%)", color="grey")
    ax2.tick_params(axis="y", labelcolor="grey")
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:.1f}%"))

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", framealpha=0.7)

    plt.title("Monthly Net Revenue & MoM Growth (2022–2024)", fontsize=14, fontweight="bold")
    fig.autofmt_xdate(rotation=30)

    out = FIGURES_DIR / "revenue_trend.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"  [PNG] Saved {out.name}")


def chart_category_breakdown(df: pd.DataFrame) -> None:
    """Horizontal bar chart of revenue by category with profit margin % labels."""
    df_sorted = df.sort_values("revenue")

    fig, ax = plt.subplots(figsize=(10, max(4, len(df_sorted) * 0.55)))
    bars = ax.barh(df_sorted["category"], df_sorted["revenue"],
                   color=sns.color_palette("muted", len(df_sorted)))
    ax.set_xlabel("Net Revenue ($)")
    ax.set_title("Revenue by Product Category", fontsize=14, fontweight="bold")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:,.0f}"))

    # Annotate with margin %
    for bar, margin in zip(bars, df_sorted["profit_margin_pct"]):
        x_pos = bar.get_width()
        ax.text(x_pos * 1.01, bar.get_y() + bar.get_height() / 2,
                f"{margin:.1f}% margin",
                va="center", ha="left", fontsize=9, color="#555555")

    ax.set_xlim(right=df_sorted["revenue"].max() * 1.18)
    sns.despine(left=True, bottom=False)

    out = FIGURES_DIR / "category_breakdown.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"  [PNG] Saved {out.name}")


def chart_cohort_retention(df: pd.DataFrame) -> None:
    """Heatmap of cohort retention rates (months 0–6)."""
    pivot = df.pivot_table(
        index="cohort_month",
        columns="months_since_cohort",
        values="retention_rate_pct"
    )
    pivot.columns = [f"Month {c}" for c in pivot.columns]
    # Keep only cohorts with enough history (at least month 0 present)
    pivot = pivot.dropna(subset=["Month 0"])
    # Limit to most recent 18 cohorts for readability
    pivot = pivot.tail(18)

    fig, ax = plt.subplots(figsize=(13, max(5, len(pivot) * 0.45)))
    sns.heatmap(
        pivot,
        annot=True,
        fmt=".1f",
        linewidths=0.4,
        cmap="YlOrRd_r",
        cbar_kws={"label": "Retention Rate (%)"},
        ax=ax,
        vmin=0,
        vmax=100
    )
    ax.set_title("Cohort Retention Rates — First 6 Months", fontsize=14, fontweight="bold")
    ax.set_xlabel("Months Since First Purchase")
    ax.set_ylabel("Cohort (First Purchase Month)")
    fig.autofmt_xdate(rotation=30)

    out = FIGURES_DIR / "cohort_retention.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"  [PNG] Saved {out.name}")


def chart_rfm_segments(df: pd.DataFrame) -> None:
    """Bar chart of customer count by RFM segment."""
    order = ["Champions", "Loyal Customers", "Potential Loyalists",
             "At Risk", "Hibernating", "Lost"]
    counts = (
        df.groupby("rfm_segment")
          .size()
          .reindex(order)
          .dropna()
          .astype(int)
          .reset_index()
    )
    counts.columns = ["segment", "count"]

    palette = {
        "Champions": "#2ca02c",
        "Loyal Customers": "#17becf",
        "Potential Loyalists": "#1f77b4",
        "At Risk": "#ff7f0e",
        "Hibernating": "#d62728",
        "Lost": "#7f7f7f",
    }
    colors = [palette.get(s, "#aec7e8") for s in counts["segment"]]

    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.bar(counts["segment"], counts["count"], color=colors, edgecolor="white")
    ax.set_ylabel("Number of Customers")
    ax.set_title("Customer Distribution by RFM Segment", fontsize=14, fontweight="bold")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x):,}"))

    for bar, cnt in zip(bars, counts["count"]):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + counts["count"].max() * 0.01,
                f"{cnt:,}", ha="center", va="bottom", fontsize=10, fontweight="bold")

    sns.despine()
    fig.autofmt_xdate(rotation=20)

    out = FIGURES_DIR / "rfm_segments.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"  [PNG] Saved {out.name}")


# ===========================================================================
# KPI Summary Text
# ===========================================================================

def write_kpi_summary(kpi: pd.DataFrame) -> None:
    """Write latest-month KPIs to reports/kpi_summary.txt."""
    if kpi.empty:
        print("  [WARN] No KPI data available — skipping kpi_summary.txt")
        return

    row = kpi.iloc[0]
    month_label = str(row.get("year_month", "N/A"))

    def fmt_currency(val):
        try:
            return f"${float(val):>12,.2f}"
        except (TypeError, ValueError):
            return "           N/A"

    def fmt_pct(val):
        try:
            return f"{float(val):>8.2f}%"
        except (TypeError, ValueError):
            return "     N/A"

    def fmt_int(val):
        try:
            return f"{int(val):>10,}"
        except (TypeError, ValueError):
            return "       N/A"

    mom_growth = row.get("mom_growth_pct")
    mom_arrow = ""
    try:
        v = float(mom_growth)
        mom_arrow = " ▲" if v >= 0 else " ▼"
    except (TypeError, ValueError):
        pass

    content = f"""\
================================================================================
  BUSINESS INTELLIGENCE PIPELINE — KPI SUMMARY
  Reporting Period : {month_label}
  Generated        : {pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")}
================================================================================

  REVENUE
  -------
  Total Net Revenue          {fmt_currency(row.get("total_revenue"))}
  Prior Month Revenue        {fmt_currency(row.get("prior_month_revenue"))}
  MoM Revenue Growth         {fmt_pct(mom_growth)}{mom_arrow}

  ORDERS & TRANSACTIONS
  ---------------------
  Total Orders               {fmt_int(row.get("total_orders"))}
  Average Order Value (AOV)  {fmt_currency(row.get("aov"))}

  CUSTOMERS
  ---------
  Monthly Active Customers   {fmt_int(row.get("mac"))}
  New Customers              {fmt_int(row.get("new_customers"))}
  Returning Customers        {fmt_int(int(row.get("mac", 0)) - int(row.get("new_customers", 0)))}
  ARPU                       {fmt_currency(row.get("arpu"))}

  PROFITABILITY
  -------------
  Gross Margin %             {fmt_pct(row.get("gross_margin_pct"))}

================================================================================
  Notes:
  - All figures are for COMPLETED transactions only.
  - New Customers = distinct customers whose first purchase falls in this period.
  - ARPU = Total Revenue / Monthly Active Customers.
  - Gross Margin % = Gross Profit / Net Revenue.
================================================================================
"""

    KPI_TXT.parent.mkdir(parents=True, exist_ok=True)
    KPI_TXT.write_text(content, encoding="utf-8")
    print(f"  [TXT] Saved {KPI_TXT.name}")


# ===========================================================================
# Main
# ===========================================================================

def main() -> None:
    print("\n" + "=" * 60)
    print("  Business Intelligence Analytics Runner")
    print("=" * 60)

    print(f"\nConnecting to database: {DB_PATH}")
    conn = get_connection()

    try:
        # ------------------------------------------------------------------ #
        # Step 1 — Run queries & export CSVs
        # ------------------------------------------------------------------ #
        print("\n[1/3] Running analytical queries …")

        print("\n  > Monthly revenue trend")
        df_revenue = query_monthly_revenue(conn)
        save_csv(df_revenue, "monthly_revenue")

        print("\n  > Revenue by category")
        df_category = query_category_revenue(conn)
        save_csv(df_category, "category_revenue")

        print("\n  > RFM segmentation")
        df_rfm = query_rfm(conn)
        save_csv(df_rfm, "rfm_segments")

        print("\n  > Cohort retention")
        df_cohort = query_cohort_retention(conn)
        save_csv(df_cohort, "cohort_retention")

        print("\n  > KPI summary")
        df_kpi = query_kpis(conn)
        save_csv(df_kpi, "kpi_summary")

        # ------------------------------------------------------------------ #
        # Step 2 — Generate charts
        # ------------------------------------------------------------------ #
        print("\n[2/3] Generating charts …")

        if not df_revenue.empty:
            chart_revenue_trend(df_revenue)
        else:
            print("  [WARN] No revenue data — skipping revenue_trend.png")

        if not df_category.empty:
            chart_category_breakdown(df_category)
        else:
            print("  [WARN] No category data — skipping category_breakdown.png")

        if not df_cohort.empty:
            chart_cohort_retention(df_cohort)
        else:
            print("  [WARN] No cohort data — skipping cohort_retention.png")

        if not df_rfm.empty:
            chart_rfm_segments(df_rfm)
        else:
            print("  [WARN] No RFM data — skipping rfm_segments.png")

        # ------------------------------------------------------------------ #
        # Step 3 — KPI summary text
        # ------------------------------------------------------------------ #
        print("\n[3/3] Writing KPI summary …")
        write_kpi_summary(df_kpi)

    finally:
        conn.close()

    print("\n" + "=" * 60)
    print("  Analytics run complete.")
    print(f"  CSVs  → {PROCESSED_DIR}")
    print(f"  PNGs  → {FIGURES_DIR}")
    print(f"  KPIs  → {KPI_TXT}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
