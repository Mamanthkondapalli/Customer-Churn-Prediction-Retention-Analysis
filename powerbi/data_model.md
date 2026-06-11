# Power BI Data Model — Business Intelligence Pipeline

This document describes the Power BI data model, connection options, table
relationships, recommended report pages, and slicer configuration for the
End-to-End Business Intelligence Pipeline project.

---

## Star Schema Overview

The model follows a classic **star schema**: one central fact table surrounded
by four dimension tables. All joins are inbound to `fact_transactions`.

```
                        ┌─────────────────────┐
                        │    dim_date          │
                        │─────────────────────│
                        │ date (PK)            │
                        │ year                 │
                        │ quarter              │
                        │ month / month_name   │
                        │ week_of_year         │
                        │ day_of_week          │
                        │ day_name             │
                        │ is_weekend           │
                        │ is_holiday           │
                        └──────────┬──────────┘
                                   │  1
                                   │
┌──────────────────────┐           │            ┌──────────────────────┐
│   dim_customers       │   1       │       1   │    dim_products       │
│──────────────────────│           │            │──────────────────────│
│ customer_id (PK)     ├───────────┤            │ product_id (PK)      │
│ first_name           │           │            │ product_name         │
│ last_name            │           │            │ category             │
│ email                │           │            │ unit_price           │
│ signup_date          │           │            │ cost_price           │
│ country              │           ▼            │ is_subscription      │
│ channel_acquisition  │    ┌──────────────┐    └──────────┬───────────┘
│ customer_segment     │    │fact_transact │              │ 1
│ age_group            ├───►│ ions         │◄─────────────┘
└──────────────────────┘  * │──────────────│ *
                             │ transaction_id│
                             │ customer_id  │◄───────────────────────────┐
                             │ product_id   │                            │ 1
                             │ channel_id   │                            │
                             │ transaction_ │    ┌──────────────────────┐│
                             │  date        │    │   dim_channels        ││
                             │ quantity     │    │──────────────────────││
                             │ unit_price   │    │ channel_id (PK)      ├┘
                             │ discount_pct │    │ channel_name         │
                             │ gross_revenue│    │ channel_type         │
                             │ net_revenue  │    │ cost_per_acquisition │
                             │ transaction_ │    └──────────────────────┘
                             │  status      │
                             │ is_first_    │
                             │  purchase    │
                             │ cost_of_goods│
                             │ gross_profit │
                             │ profit_margin│
                             │ year_month   │
                             │ customer_age_│
                             │  days        │
                             │ ltv_to_date  │
                             └──────────────┘
```

---

## Table Relationships

| From (many side) | Join Column | To (one side) | Join Column | Cardinality | Direction |
|---|---|---|---|---|---|
| `fact_transactions` | `customer_id` | `dim_customers` | `customer_id` | Many-to-One | Single (→ dim) |
| `fact_transactions` | `product_id` | `dim_products` | `product_id` | Many-to-One | Single (→ dim) |
| `fact_transactions` | `channel_id` | `dim_channels` | `channel_id` | Many-to-One | Single (→ dim) |
| `fact_transactions` | `transaction_date` | `dim_date` | `date` | Many-to-One | Single (→ dim) |

**Cross-filter direction** is always Single (from fact to dimension) to avoid
ambiguous filter paths and unintended cross-dimension filtering.

**Active vs inactive relationships:** All four relationships are active. No
role-playing dimensions are required in this model.

---

## Connecting Power BI to the Data

### Option A — Import from CSV files (recommended for demos and sharing)

After running the full pipeline (`generate_data.py` → `etl_pipeline.py` →
`analytics.py`), the `data/processed/` folder contains pre-aggregated CSVs
ready for direct import:

| CSV file | Contents |
|---|---|
| `analytics_monthly_revenue.csv` | Monthly revenue trend with MoM growth |
| `analytics_category_revenue.csv` | Revenue and margin by product category |
| `analytics_rfm_segments.csv` | Per-customer RFM scores and segment labels |
| `analytics_cohort_retention.csv` | Cohort retention rates (months 0–6) |
| `analytics_kpi_summary.csv` | Latest-month KPI snapshot |

**Steps:**
1. Open Power BI Desktop → **Get Data** → **Text/CSV**
2. Navigate to `data/processed/` and import each file
3. In **Power Query**, promote the first row as headers and set correct data types
4. Click **Close & Apply**
5. Create relationships manually in **Model view** if building a combined model

### Option B — Direct SQLite connection (full star schema)

Power BI Desktop can query SQLite via an ODBC driver:

1. Install the [SQLite ODBC Driver](http://www.ch-werner.de/sqliteodbc/) for your
   OS
2. In Power BI Desktop → **Get Data** → **ODBC**
3. Select the SQLite DSN (or use the connection string:
   `Driver={SQLite3 ODBC Driver};Database=<absolute_path_to>/data/bi_database.db`)
4. Select all five tables: `fact_transactions`, `dim_customers`, `dim_products`,
   `dim_channels`, `dim_date`
5. Choose **Import** mode for best performance (DirectQuery is possible but adds
   latency for aggregations on large tables)
6. Set `dim_date[date]` as the **Date Table** via **Table tools → Mark as date table**
7. Verify all four relationships in **Model view** and set cross-filter direction to
   Single

**Note:** SQLite does not support row-level security (RLS) natively. If RLS is
required, migrate the database to PostgreSQL or Azure SQL and update the
connection string accordingly.

---

## Recommended Report Pages

### Page 1 — Executive Summary

**Purpose:** One-glance health check for leadership. Answers "how are we doing
this month?"

**Visuals:**
- KPI cards: Total Revenue, Total Orders, MAC, Gross Margin %, MoM Revenue Growth %
- Gauge: Revenue Target Achievement %
- Line chart: Running Total Revenue vs prior-year YTD
- Clustered bar: Revenue by customer segment (current month)
- Small multiples card: ARPU, AOV, New Customers, Discount Impact

**Key measures:** Total Revenue, Total Orders, MAC, Gross Margin %,
MoM Revenue Growth %, Revenue Target Achievement %, Running Total Revenue, ARPU,
AOV, New Customers This Period, Discount Impact

---

### Page 2 — Revenue Deep Dive

**Purpose:** Detailed product and transaction analysis. Answers "where is revenue
coming from?"

**Visuals:**
- Matrix: Revenue by product category × year/quarter (with drill-through to product)
- Horizontal bar: Top N Products Revenue (connected to What-If slicer)
- Scatter: Gross Margin % vs Total Revenue by product (bubble = order volume)
- Waterfall: Gross Revenue → Discount Impact → Net Revenue → Gross Profit
- Table: Product-level detail with product_name, category, revenue, margin %

**Key measures:** Total Revenue, Gross Margin %, Top N Products Revenue,
Discount Impact, Average Order Value (AOV)

**Drill-through:** Configure a drill-through page on `dim_products[product_name]`
showing transaction-level detail filtered to that product.

---

### Page 3 — Customer Analytics

**Purpose:** Customer health, lifecycle, and segmentation analysis.

**Visuals:**
- Matrix heatmap: Cohort retention (cohort_month rows × Month 0–6 columns,
  conditional formatting on retention_rate_pct)
- Clustered bar: Customer count by RFM segment
- Line: Monthly Active Customers vs New Customers vs Returning Customers
- KPI cards: CLV, ARPU, Conversion Rate, Customer Retention Rate
- Treemap: Revenue contribution by customer segment

**Key measures:** Monthly Active Customers (MAC), New Customers This Period,
Returning Customers, Customer Retention Rate, Customer Lifetime Value (CLV),
ARPU, Conversion Rate, Cohort Month

---

### Page 4 — Channel Performance

**Purpose:** Marketing efficiency and acquisition ROI by channel.

**Visuals:**
- Bar: Total Revenue by channel_name
- Bar: CAC by channel_name (with target reference line)
- Scatter: CAC (x) vs CLV (y) by channel (bubble = customer count) — CAC:CLV
  ratio should ideally be 1:3 or better
- Line: New Customers over time split by channel
- Table: channel_name, customers_acquired, Total Revenue, CAC,
  Revenue per Acquisition Channel, Conversion Rate

**Key measures:** Revenue per Acquisition Channel, CAC, Conversion Rate,
New Customers This Period, Customer Lifetime Value (CLV)

---

### Page 5 — Trend Analysis

**Purpose:** Long-horizon patterns, seasonality, and forward-looking forecasting.

**Visuals:**
- Line: Monthly net revenue with MoM and YoY growth % on secondary axes
- Bar: Revenue by quarter with QoQ growth % labels
- Line: Current-year vs prior-year revenue overlay (running totals)
- Decomposition tree: Drill into revenue by year → quarter → month → category →
  channel
- Line with forecast: Power BI built-in analytics pane forecast (12-month
  horizon, 95 % confidence interval)

**Key measures:** Total Revenue, MoM Revenue Growth %, YoY Revenue Growth %,
Running Total Revenue

---

## Slicer Recommendations

Place shared slicers on a **slicer panel** (hidden by default, toggled via a
bookmark button) or in a persistent top-of-page strip. Sync slicers across all
five pages using **View → Sync slicers**.

| Slicer | Field | Type | Default |
|---|---|---|---|
| Date range | `dim_date[date]` | Between (date picker) | Last 12 months |
| Year | `dim_date[year]` | List (multi-select) | All |
| Quarter | `dim_date[quarter]` | List (multi-select) | All |
| Country | `dim_customers[country]` | Dropdown (search) | All |
| Customer segment | `dim_customers[customer_segment]` | List (multi-select) | All |
| Age group | `dim_customers[age_group]` | List | All |
| Acquisition channel | `dim_channels[channel_name]` | List (multi-select) | All |
| Product category | `dim_products[category]` | List (multi-select) | All |
| Transaction status | `fact_transactions[transaction_status]` | List | completed |

**Tip:** Lock the Transaction Status slicer to "completed" on all pages and hide
it from the report canvas so consumers cannot accidentally include refunded or
pending rows.

---

## Performance Recommendations

1. **Import mode over DirectQuery** — the SQLite database is small enough to fit
   in memory; Import mode enables all DAX time-intelligence functions and
   dramatically faster visuals.
2. **Aggregations table** — for datasets above 10 M rows, create a
   `fact_transactions_monthly_agg` import table and configure Power BI
   aggregations to hit the summary table first.
3. **Disable auto date/time** — turn off File → Options → Auto date/time to
   prevent Power BI from creating hidden date tables for every date column.
   Use `dim_date` exclusively.
4. **Mark dim_date as a Date Table** — required for `SAMEPERIODLASTYEAR`,
   `DATESYTD`, `PREVIOUSMONTH` and other time-intelligence functions to work
   correctly.
5. **Reduce cardinality** — `year_month` (VARCHAR "YYYY-MM") in `fact_transactions`
   is a pre-computed low-cardinality column ideal for group-by operations; use it
   in visuals that need month-level granularity instead of `transaction_date`.
