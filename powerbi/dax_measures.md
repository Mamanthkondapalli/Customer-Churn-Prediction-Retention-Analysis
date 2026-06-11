# DAX Measures Reference — Business Intelligence Pipeline

This document catalogues all DAX measures used across the Power BI report. Every
measure lives in the dedicated **Measures** table (no columns, measures only) so
that it is easy to locate in the Fields pane and reuse across visuals.

Conventions used throughout:

- `fact_transactions` — the central fact table (transactions)
- `dim_customers`, `dim_products`, `dim_channels`, `dim_date` — dimension tables
- All revenue figures are **net_revenue** (after discounts) unless stated otherwise
- Time-intelligence functions assume the **dim_date[date]** column is marked as
  a Date Table in the model

---

## Table: Measures

---

### 1. Total Revenue

```dax
Total Revenue =
SUMX(
    FILTER(
        fact_transactions,
        fact_transactions[transaction_status] = "completed"
    ),
    fact_transactions[net_revenue]
)
```

**Explanation:** Sums `net_revenue` (post-discount revenue) for every completed
transaction. The explicit `FILTER` ensures refunded or pending rows are always
excluded, regardless of any visual-level filter context.

**Used on:** Executive Summary, Revenue Deep Dive, Trend Analysis

---

### 2. Total Orders

```dax
Total Orders =
COUNTROWS(
    FILTER(
        fact_transactions,
        fact_transactions[transaction_status] = "completed"
    )
)
```

**Explanation:** Counts the number of completed transaction rows. Together with
[Total Revenue] this is the foundation for AOV and ARPU calculations.

**Used on:** Executive Summary, Revenue Deep Dive, Channel Performance

---

### 3. Average Order Value (AOV)

```dax
Average Order Value (AOV) =
DIVIDE(
    [Total Revenue],
    [Total Orders]
)
```

**Explanation:** Mean revenue per completed order. `DIVIDE` safely returns BLANK
instead of a division-by-zero error when there are no orders in the filter context.

**Used on:** Executive Summary, Revenue Deep Dive

---

### 4. Gross Margin %

```dax
Gross Margin % =
DIVIDE(
    SUMX(
        FILTER(fact_transactions, fact_transactions[transaction_status] = "completed"),
        fact_transactions[gross_profit]
    ),
    SUMX(
        FILTER(fact_transactions, fact_transactions[transaction_status] = "completed"),
        fact_transactions[net_revenue]
    )
)
```

**Explanation:** Blended gross margin expressed as a ratio (format as percentage
in the visual). Gross profit is pre-calculated in the fact table as
`net_revenue - cost_of_goods`.

**Used on:** Executive Summary, Revenue Deep Dive, Channel Performance

---

### 5. Monthly Active Customers (MAC)

```dax
Monthly Active Customers (MAC) =
CALCULATE(
    DISTINCTCOUNT(fact_transactions[customer_id]),
    fact_transactions[transaction_status] = "completed",
    DATESMTD(dim_date[date])
)
```

**Explanation:** Count of unique customers who completed at least one transaction
within the current month in the filter context. `DATESMTD` restricts the date
window to month-to-date so the measure is always scoped to a single calendar month.

**Used on:** Executive Summary, Customer Analytics, Channel Performance

---

### 6. New Customers This Period

```dax
New Customers This Period =
CALCULATE(
    DISTINCTCOUNT(fact_transactions[customer_id]),
    FILTER(
        fact_transactions,
        fact_transactions[transaction_status] = "completed"
            && fact_transactions[is_first_purchase] = 1
    )
)
```

**Explanation:** Counts customers whose `is_first_purchase` flag is set to 1 in
the current filter context. The flag is pre-computed in the ETL pipeline and marks
the very first completed transaction for each customer.

**Used on:** Customer Analytics, Channel Performance

---

### 7. Returning Customers

```dax
Returning Customers =
[Monthly Active Customers (MAC)] - [New Customers This Period]
```

**Explanation:** Derived by subtracting new customers from total active customers.
A negative value would indicate a data quality issue (more first-purchases than
active customers) and should be investigated.

**Used on:** Customer Analytics

---

### 8. Customer Retention Rate

```dax
Customer Retention Rate =
VAR CustomersThisMonth =
    CALCULATE(
        DISTINCTCOUNT(fact_transactions[customer_id]),
        fact_transactions[transaction_status] = "completed"
    )
VAR CustomersPriorMonth =
    CALCULATE(
        DISTINCTCOUNT(fact_transactions[customer_id]),
        fact_transactions[transaction_status] = "completed",
        PREVIOUSMONTH(dim_date[date])
    )
RETURN
    DIVIDE(
        CustomersThisMonth - [New Customers This Period],
        CustomersPriorMonth
    )
```

**Explanation:** Classic month-over-month retention: the share of last month's
customers who purchased again this month. `PREVIOUSMONTH` shifts the entire filter
context back one calendar month. Values above 1.0 are possible when returning
customers reactivate en masse and should be capped at 1.0 in the visual format.

**Used on:** Customer Analytics, Executive Summary

---

### 9. MoM Revenue Growth %

```dax
MoM Revenue Growth % =
VAR CurrentRevenue = [Total Revenue]
VAR PriorMonthRevenue =
    CALCULATE(
        [Total Revenue],
        PREVIOUSMONTH(dim_date[date])
    )
RETURN
    DIVIDE(
        CurrentRevenue - PriorMonthRevenue,
        PriorMonthRevenue
    )
```

**Explanation:** Percentage change in Total Revenue compared with the immediately
preceding calendar month. Displays as BLANK when there is no prior-month data
(e.g., the very first month in the dataset).

**Used on:** Executive Summary, Trend Analysis

---

### 10. YoY Revenue Growth %

```dax
YoY Revenue Growth % =
VAR CurrentRevenue = [Total Revenue]
VAR SamePeriodLastYear =
    CALCULATE(
        [Total Revenue],
        SAMEPERIODLASTYEAR(dim_date[date])
    )
RETURN
    DIVIDE(
        CurrentRevenue - SamePeriodLastYear,
        SamePeriodLastYear
    )
```

**Explanation:** Year-over-year growth using `SAMEPERIODLASTYEAR` to pull the
equivalent date range from 12 months prior. Works correctly with partial-month
or partial-year selections because Power BI's time-intelligence engine aligns
the date boundaries automatically.

**Used on:** Trend Analysis, Executive Summary

---

### 11. ARPU (Average Revenue per User)

```dax
ARPU =
DIVIDE(
    [Total Revenue],
    [Monthly Active Customers (MAC)]
)
```

**Explanation:** Average revenue generated per active customer in the period.
Higher ARPU alongside flat or growing MAC indicates successful upsell/cross-sell
motions.

**Used on:** Executive Summary, Customer Analytics

---

### 12. Conversion Rate

```dax
Conversion Rate =
VAR CustomersWithPurchase =
    CALCULATE(
        DISTINCTCOUNT(fact_transactions[customer_id]),
        fact_transactions[transaction_status] = "completed"
    )
VAR TotalSignedUp =
    DISTINCTCOUNT(dim_customers[customer_id])
RETURN
    DIVIDE(CustomersWithPurchase, TotalSignedUp)
```

**Explanation:** Proportion of signed-up customers (from `dim_customers`) who
have made at least one completed purchase in the filter context. A low conversion
rate against a large customer base suggests a significant monetisation opportunity.

**Used on:** Channel Performance, Customer Analytics

---

### 13. Customer Lifetime Value (CLV)

```dax
Customer Lifetime Value (CLV) =
AVERAGEX(
    VALUES(dim_customers[customer_id]),
    CALCULATE(
        SUM(fact_transactions[net_revenue]),
        fact_transactions[transaction_status] = "completed"
    )
)
```

**Explanation:** Average total revenue per customer across all their completed
transactions. `AVERAGEX` iterates over each unique `customer_id` in scope,
computes their cumulative revenue, then averages across the group. Apply a
"All Dates" slicer override to get the true lifetime figure rather than a
period-scoped average.

**Used on:** Customer Analytics

---

### 14. Revenue per Acquisition Channel

```dax
Revenue per Acquisition Channel =
CALCULATE(
    [Total Revenue],
    ALLEXCEPT(dim_channels, dim_channels[channel_name])
)
```

**Explanation:** Locks the filter context to a single channel while passing
through any other active slicers (date, country, segment). Most useful as a
table or bar chart value when dim_channels[channel_name] is on the axis.

**Used on:** Channel Performance

---

### 15. Discount Impact

```dax
Discount Impact =
SUMX(
    FILTER(
        fact_transactions,
        fact_transactions[transaction_status] = "completed"
    ),
    fact_transactions[gross_revenue] - fact_transactions[net_revenue]
)
```

**Explanation:** Total revenue foregone due to discounting — the difference
between full-price gross revenue and the discounted net revenue. Monitoring this
alongside Gross Margin % reveals whether promotional activity is eroding
profitability.

**Used on:** Revenue Deep Dive, Executive Summary

---

### 16. Customer Acquisition Cost (CAC)

```dax
CAC =
DIVIDE(
    SUMX(
        VALUES(dim_channels[channel_id]),
        CALCULATE(
            DISTINCTCOUNT(fact_transactions[customer_id]),
            fact_transactions[is_first_purchase] = 1
        )
        * RELATED(dim_channels[cost_per_acquisition])
    ),
    CALCULATE(
        DISTINCTCOUNT(fact_transactions[customer_id]),
        fact_transactions[is_first_purchase] = 1
    )
)
```

**Explanation:** Weighted average cost to acquire a new customer. For each
channel the formula multiplies the channel's `cost_per_acquisition` by the
number of new customers sourced from that channel, then divides the total spend
by total new customers. This gives a blended CAC across channels in the current
filter context.

**Used on:** Channel Performance

---

### 17. Running Total Revenue (YTD)

```dax
Running Total Revenue =
CALCULATE(
    [Total Revenue],
    DATESYTD(dim_date[date])
)
```

**Explanation:** Cumulative revenue from January 1st of the current year to the
last date in the filter context. Using this on a line chart shows the year-to-date
trajectory and makes it easy to compare against prior-year YTD using a second
line with `DATESYTD(..., SAMEPERIODLASTYEAR(...))`.

**Used on:** Trend Analysis, Executive Summary

---

### 18. Revenue Target Achievement %

```dax
Revenue Target Achievement % =
VAR RevenueTarget =
    CALCULATE(
        [Total Revenue],
        SAMEPERIODLASTYEAR(dim_date[date])
    ) * 1.10
RETURN
    DIVIDE([Total Revenue], RevenueTarget)
```

**Explanation:** Measures actual revenue against a dynamic target defined as
110 % of the same period last year. The multiplier (1.10) can be adjusted to
reflect official planning assumptions. Values above 1.0 mean the target was
beaten; below 1.0 means it was missed. Display as a gauge or KPI card.

**Used on:** Executive Summary

---

### 19. Top N Products Revenue

```dax
Top N Products Revenue =
VAR TopN = 10   -- adjust via a What-If parameter slicer
VAR ProductRank =
    RANKX(
        ALL(dim_products[product_name]),
        [Total Revenue],
        ,
        DESC,
        DENSE
    )
RETURN
    IF(ProductRank <= TopN, [Total Revenue])
```

**Explanation:** Returns [Total Revenue] only for the top-N products by revenue,
returning BLANK for all others so that low-revenue products are excluded from
visuals automatically. Connect `TopN` to a Power BI What-If parameter (integer
slicer, 1–50) to let report viewers adjust the cut-off interactively.

**Used on:** Revenue Deep Dive

---

### 20. Cohort Month

```dax
Cohort Month =
VAR CustomerFirstTx =
    CALCULATE(
        MIN(fact_transactions[transaction_date]),
        fact_transactions[transaction_status] = "completed",
        ALLEXCEPT(fact_transactions, fact_transactions[customer_id])
    )
RETURN
    DATEDIFF(
        RELATED(dim_customers[signup_date]),
        CustomerFirstTx,
        MONTH
    )
```

**Explanation:** Calculates how many months elapsed between a customer's signup
date (from `dim_customers`) and their very first completed transaction. Month 0
means they converted in their signup month; Month 1 means one month later, and
so on. Use as an axis in a cohort retention matrix with [Customer Retention Rate]
as the value.

**Used on:** Customer Analytics

---

## Quick Reference Table

| # | Measure Name | Category | Dashboard Page(s) |
|---|---|---|---|
| 1 | Total Revenue | Revenue | Executive Summary, Revenue Deep Dive, Trend Analysis |
| 2 | Total Orders | Volume | Executive Summary, Revenue Deep Dive, Channel Performance |
| 3 | Average Order Value (AOV) | Revenue | Executive Summary, Revenue Deep Dive |
| 4 | Gross Margin % | Profitability | Executive Summary, Revenue Deep Dive, Channel Performance |
| 5 | Monthly Active Customers (MAC) | Customers | Executive Summary, Customer Analytics, Channel Performance |
| 6 | New Customers This Period | Customers | Customer Analytics, Channel Performance |
| 7 | Returning Customers | Customers | Customer Analytics |
| 8 | Customer Retention Rate | Customers | Customer Analytics, Executive Summary |
| 9 | MoM Revenue Growth % | Growth | Executive Summary, Trend Analysis |
| 10 | YoY Revenue Growth % | Growth | Trend Analysis, Executive Summary |
| 11 | ARPU | Revenue | Executive Summary, Customer Analytics |
| 12 | Conversion Rate | Customers | Channel Performance, Customer Analytics |
| 13 | Customer Lifetime Value (CLV) | Customers | Customer Analytics |
| 14 | Revenue per Acquisition Channel | Revenue | Channel Performance |
| 15 | Discount Impact | Profitability | Revenue Deep Dive, Executive Summary |
| 16 | CAC | Marketing | Channel Performance |
| 17 | Running Total Revenue | Revenue | Trend Analysis, Executive Summary |
| 18 | Revenue Target Achievement % | Performance | Executive Summary |
| 19 | Top N Products Revenue | Revenue | Revenue Deep Dive |
| 20 | Cohort Month | Customers | Customer Analytics |
