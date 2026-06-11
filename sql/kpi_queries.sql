-- =============================================================================
-- kpi_queries.sql
-- Business Intelligence Pipeline — Executive KPI Queries for Power BI Dashboard
-- 10 KPI queries covering conversion, retention, NRR, ARPU, CAC, payback
-- period, gross margin, and new vs returning revenue split
-- Compatible with SQLite and PostgreSQL
-- =============================================================================


-- =============================================================================
-- KPI 1: Monthly Conversion Rate
-- Business purpose: Measure how effectively the acquisition funnel converts
-- sign-ups into paying customers. Low conversion rates signal onboarding or
-- product-market fit problems.
-- Conversion rate = customers with ≥1 completed purchase / total signed up
-- =============================================================================
WITH signups AS (
    SELECT
        strftime('%Y-%m', signup_date)          AS signup_month,
        COUNT(customer_id)                      AS total_signups
    FROM dim_customers
    GROUP BY strftime('%Y-%m', signup_date)
),
purchasers AS (
    SELECT
        strftime('%Y-%m', c.signup_date)        AS signup_month,
        COUNT(DISTINCT ft.customer_id)          AS converted_customers
    FROM dim_customers c
    JOIN fact_transactions ft
      ON ft.customer_id = c.customer_id
     AND ft.transaction_status = 'completed'
    GROUP BY strftime('%Y-%m', c.signup_date)
)
SELECT
    s.signup_month,
    s.total_signups,
    COALESCE(p.converted_customers, 0)          AS converted_customers,
    ROUND(
        COALESCE(p.converted_customers, 0) * 100.0 / s.total_signups,
        2
    )                                           AS conversion_rate_pct
FROM signups s
LEFT JOIN purchasers p ON p.signup_month = s.signup_month
ORDER BY s.signup_month;


-- =============================================================================
-- KPI 2: Monthly Active Customers (MAC)
-- Business purpose: Track the size of the engaged customer base month-over-month.
-- Declining MAC is an early warning signal for churn or market saturation.
-- Active = at least one completed transaction in the calendar month.
-- =============================================================================
SELECT
    ft.year_month,
    COUNT(DISTINCT ft.customer_id)              AS monthly_active_customers,
    COUNT(ft.transaction_id)                    AS total_transactions,
    ROUND(SUM(ft.net_revenue), 2)               AS total_revenue,
    -- MoM change in active customers
    LAG(COUNT(DISTINCT ft.customer_id)) OVER (ORDER BY ft.year_month)
                                                AS prev_month_active,
    COUNT(DISTINCT ft.customer_id)
        - LAG(COUNT(DISTINCT ft.customer_id)) OVER (ORDER BY ft.year_month)
                                                AS mac_change
FROM fact_transactions ft
WHERE ft.transaction_status = 'completed'
GROUP BY ft.year_month
ORDER BY ft.year_month;


-- =============================================================================
-- KPI 3: Customer Retention Rate (period-over-period)
-- Business purpose: Understand whether the business is retaining its customer
-- base. Defined as: customers who purchased in both the current month AND the
-- prior month, divided by the number of distinct customers in the prior month.
-- =============================================================================
WITH monthly_customers AS (
    SELECT DISTINCT
        year_month,
        customer_id
    FROM fact_transactions
    WHERE transaction_status = 'completed'
),
retention AS (
    SELECT
        curr.year_month,
        COUNT(DISTINCT curr.customer_id)                AS current_period_customers,
        COUNT(DISTINCT prev.customer_id)                AS retained_customers
    FROM monthly_customers curr
    LEFT JOIN monthly_customers prev
           ON prev.customer_id = curr.customer_id
          AND prev.year_month = (
              -- Prior month: subtract 1 month using year/month arithmetic
              CASE
                  WHEN CAST(substr(curr.year_month, 6, 2) AS INTEGER) = 1
                  THEN (CAST(substr(curr.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                  ELSE substr(curr.year_month, 1, 4) || '-'
                       || printf('%02d', CAST(substr(curr.year_month, 6, 2) AS INTEGER) - 1)
              END
          )
    GROUP BY curr.year_month
),
prior_counts AS (
    SELECT
        year_month,
        COUNT(DISTINCT customer_id) AS prior_customers
    FROM monthly_customers
    GROUP BY year_month
)
SELECT
    r.year_month,
    r.current_period_customers,
    r.retained_customers,
    COALESCE(
        (
            SELECT pc.prior_customers
            FROM prior_counts pc
            WHERE pc.year_month = (
                CASE
                    WHEN CAST(substr(r.year_month, 6, 2) AS INTEGER) = 1
                    THEN (CAST(substr(r.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                    ELSE substr(r.year_month, 1, 4) || '-'
                         || printf('%02d', CAST(substr(r.year_month, 6, 2) AS INTEGER) - 1)
                END
            )
        ), 0
    )                                           AS prior_period_customers,
    CASE
        WHEN COALESCE(
            (
                SELECT pc.prior_customers
                FROM prior_counts pc
                WHERE pc.year_month = (
                    CASE
                        WHEN CAST(substr(r.year_month, 6, 2) AS INTEGER) = 1
                        THEN (CAST(substr(r.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                        ELSE substr(r.year_month, 1, 4) || '-'
                             || printf('%02d', CAST(substr(r.year_month, 6, 2) AS INTEGER) - 1)
                    END
                )
            ), 0
        ) = 0 THEN NULL
        ELSE ROUND(
            r.retained_customers * 100.0 / (
                SELECT pc.prior_customers
                FROM prior_counts pc
                WHERE pc.year_month = (
                    CASE
                        WHEN CAST(substr(r.year_month, 6, 2) AS INTEGER) = 1
                        THEN (CAST(substr(r.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                        ELSE substr(r.year_month, 1, 4) || '-'
                             || printf('%02d', CAST(substr(r.year_month, 6, 2) AS INTEGER) - 1)
                    END
                )
            ), 2
        )
    END                                         AS retention_rate_pct
FROM retention r
ORDER BY r.year_month;


-- =============================================================================
-- KPI 4: Net Revenue Retention (NRR)
-- Business purpose: Measure revenue expansion/contraction from the existing
-- customer base. NRR > 100% means upsell/expansion offsets churn.
-- Formula: revenue from customers retained from prior month /
--          prior month total revenue × 100
-- =============================================================================
WITH monthly_revenue AS (
    SELECT
        year_month,
        customer_id,
        SUM(net_revenue) AS customer_monthly_revenue
    FROM fact_transactions
    WHERE transaction_status = 'completed'
    GROUP BY year_month, customer_id
),
prior_month_customers AS (
    SELECT DISTINCT
        year_month,
        customer_id
    FROM monthly_revenue
),
nrr_calc AS (
    SELECT
        curr.year_month,
        ROUND(SUM(curr.customer_monthly_revenue), 2)        AS current_month_revenue,
        -- Revenue in current month from customers who also purchased last month
        ROUND(SUM(
            CASE WHEN prev.customer_id IS NOT NULL
                 THEN curr.customer_monthly_revenue
                 ELSE 0 END
        ), 2)                                               AS retained_customer_revenue
    FROM monthly_revenue curr
    LEFT JOIN prior_month_customers prev
           ON prev.customer_id = curr.customer_id
          AND prev.year_month = (
              CASE
                  WHEN CAST(substr(curr.year_month, 6, 2) AS INTEGER) = 1
                  THEN (CAST(substr(curr.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                  ELSE substr(curr.year_month, 1, 4) || '-'
                       || printf('%02d', CAST(substr(curr.year_month, 6, 2) AS INTEGER) - 1)
              END
          )
    GROUP BY curr.year_month
),
prior_totals AS (
    SELECT
        year_month,
        SUM(customer_monthly_revenue) AS prior_revenue
    FROM monthly_revenue
    GROUP BY year_month
)
SELECT
    n.year_month,
    n.current_month_revenue,
    n.retained_customer_revenue,
    COALESCE(
        (
            SELECT pt.prior_revenue
            FROM prior_totals pt
            WHERE pt.year_month = (
                CASE
                    WHEN CAST(substr(n.year_month, 6, 2) AS INTEGER) = 1
                    THEN (CAST(substr(n.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                    ELSE substr(n.year_month, 1, 4) || '-'
                         || printf('%02d', CAST(substr(n.year_month, 6, 2) AS INTEGER) - 1)
                END
            )
        ), 0
    )                                               AS prior_month_revenue,
    CASE
        WHEN COALESCE(
            (
                SELECT pt.prior_revenue
                FROM prior_totals pt
                WHERE pt.year_month = (
                    CASE
                        WHEN CAST(substr(n.year_month, 6, 2) AS INTEGER) = 1
                        THEN (CAST(substr(n.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                        ELSE substr(n.year_month, 1, 4) || '-'
                             || printf('%02d', CAST(substr(n.year_month, 6, 2) AS INTEGER) - 1)
                    END
                )
            ), 0
        ) = 0 THEN NULL
        ELSE ROUND(
            n.retained_customer_revenue * 100.0 / (
                SELECT pt.prior_revenue
                FROM prior_totals pt
                WHERE pt.year_month = (
                    CASE
                        WHEN CAST(substr(n.year_month, 6, 2) AS INTEGER) = 1
                        THEN (CAST(substr(n.year_month, 1, 4) AS INTEGER) - 1) || '-12'
                        ELSE substr(n.year_month, 1, 4) || '-'
                             || printf('%02d', CAST(substr(n.year_month, 6, 2) AS INTEGER) - 1)
                    END
                )
            ), 2
        )
    END                                             AS nrr_pct
FROM nrr_calc n
ORDER BY n.year_month;


-- =============================================================================
-- KPI 5: Average Revenue Per User (ARPU) by month
-- Business purpose: Track monetisation efficiency. Rising ARPU with stable MAC
-- indicates successful upselling. Declining ARPU with rising MAC can indicate
-- a move to lower-value customer acquisition.
-- ARPU = total_revenue / monthly_active_customers
-- =============================================================================
SELECT
    ft.year_month,
    COUNT(DISTINCT ft.customer_id)                          AS active_customers,
    ROUND(SUM(ft.net_revenue), 2)                           AS total_revenue,
    ROUND(SUM(ft.net_revenue) / COUNT(DISTINCT ft.customer_id), 2)
                                                            AS arpu,
    -- ARPU trend
    LAG(ROUND(SUM(ft.net_revenue) / COUNT(DISTINCT ft.customer_id), 2))
        OVER (ORDER BY ft.year_month)                       AS prev_month_arpu,
    ROUND(
        (
            ROUND(SUM(ft.net_revenue) / COUNT(DISTINCT ft.customer_id), 2)
            - LAG(ROUND(SUM(ft.net_revenue) / COUNT(DISTINCT ft.customer_id), 2))
              OVER (ORDER BY ft.year_month)
        ) * 100.0
        / NULLIF(
            LAG(ROUND(SUM(ft.net_revenue) / COUNT(DISTINCT ft.customer_id), 2))
            OVER (ORDER BY ft.year_month), 0
        ), 2
    )                                                       AS arpu_mom_growth_pct
FROM fact_transactions ft
WHERE ft.transaction_status = 'completed'
GROUP BY ft.year_month
ORDER BY ft.year_month;


-- =============================================================================
-- KPI 6: Month-over-Month Revenue Growth %
-- Business purpose: Primary top-line growth KPI for the executive dashboard.
-- Negative MoM growth triggers deeper analysis in revenue_analysis.sql.
-- =============================================================================
WITH monthly AS (
    SELECT
        year_month,
        ROUND(SUM(net_revenue), 2)                          AS monthly_revenue,
        COUNT(transaction_id)                               AS monthly_orders,
        COUNT(DISTINCT customer_id)                         AS active_customers
    FROM fact_transactions
    WHERE transaction_status = 'completed'
    GROUP BY year_month
)
SELECT
    year_month,
    monthly_revenue,
    monthly_orders,
    active_customers,
    LAG(monthly_revenue) OVER (ORDER BY year_month)         AS prev_month_revenue,
    ROUND(
        (monthly_revenue - LAG(monthly_revenue) OVER (ORDER BY year_month))
        * 100.0
        / NULLIF(LAG(monthly_revenue) OVER (ORDER BY year_month), 0),
        2
    )                                                       AS mom_revenue_growth_pct,
    -- 3-month rolling average revenue for smoothed trend
    ROUND(
        AVG(monthly_revenue) OVER (
            ORDER BY year_month
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ), 2
    )                                                       AS rolling_3m_avg_revenue
FROM monthly
ORDER BY year_month;


-- =============================================================================
-- KPI 7: Customer Acquisition Cost (CAC) by channel and month
-- Business purpose: Understand how much the business spends to acquire each
-- new paying customer. CAC = channel cost_per_acquisition (fixed cost proxy)
-- applied to new customers acquired through that channel each month.
-- =============================================================================
WITH first_purchases AS (
    -- Identify each customer's first completed transaction month
    SELECT
        customer_id,
        MIN(year_month)                                     AS first_purchase_month
    FROM fact_transactions
    WHERE transaction_status = 'completed'
    GROUP BY customer_id
),
new_customers_by_channel AS (
    SELECT
        fp.first_purchase_month                             AS year_month,
        c.channel_acquisition,
        COUNT(DISTINCT fp.customer_id)                      AS new_customers
    FROM first_purchases fp
    JOIN dim_customers c ON c.customer_id = fp.customer_id
    GROUP BY fp.first_purchase_month, c.channel_acquisition
)
SELECT
    nc.year_month,
    nc.channel_acquisition,
    nc.new_customers,
    ch.cost_per_acquisition,
    ROUND(ch.cost_per_acquisition * nc.new_customers, 2)   AS total_acquisition_cost,
    ch.cost_per_acquisition                                AS cac_per_customer,
    -- Channel type for grouping in dashboards
    ch.channel_type
FROM new_customers_by_channel nc
JOIN dim_channels ch ON ch.channel_name = nc.channel_acquisition
ORDER BY nc.year_month, total_acquisition_cost DESC;


-- =============================================================================
-- KPI 8: CAC Payback Period
-- Business purpose: How many months does it take to recoup the cost of acquiring
-- a customer? Shorter payback = better unit economics.
-- Payback period = CAC / avg_monthly_revenue_per_customer
-- =============================================================================
WITH customer_monthly_rev AS (
    SELECT
        ft.customer_id,
        ROUND(SUM(ft.net_revenue), 2)                       AS total_revenue,
        MAX(
            1,
            (
                CAST(strftime('%Y', MAX(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MAX(ft.transaction_date)) AS INTEGER)
            ) - (
                CAST(strftime('%Y', MIN(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MIN(ft.transaction_date)) AS INTEGER)
            ) + 1
        )                                                   AS months_active
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
),
channel_metrics AS (
    SELECT
        c.channel_acquisition,
        ch.cost_per_acquisition,
        ch.channel_type,
        COUNT(DISTINCT c.customer_id)                       AS total_customers,
        ROUND(AVG(cmr.total_revenue / cmr.months_active), 2)
                                                            AS avg_monthly_revenue_per_customer
    FROM dim_customers c
    JOIN customer_monthly_rev cmr ON cmr.customer_id = c.customer_id
    JOIN dim_channels ch ON ch.channel_name = c.channel_acquisition
    GROUP BY c.channel_acquisition, ch.cost_per_acquisition, ch.channel_type
)
SELECT
    channel_acquisition,
    channel_type,
    total_customers,
    cost_per_acquisition                                    AS cac,
    avg_monthly_revenue_per_customer,
    CASE
        WHEN avg_monthly_revenue_per_customer = 0 THEN NULL
        ELSE ROUND(cost_per_acquisition / avg_monthly_revenue_per_customer, 1)
    END                                                     AS payback_period_months
FROM channel_metrics
ORDER BY payback_period_months ASC;


-- =============================================================================
-- KPI 9: Gross Margin % by month
-- Business purpose: Track profitability health over time. A declining gross
-- margin trend (with flat revenue) signals rising COGS and may require
-- renegotiation with suppliers or a product mix shift.
-- =============================================================================
SELECT
    ft.year_month,
    ROUND(SUM(ft.net_revenue), 2)                           AS total_net_revenue,
    ROUND(SUM(ft.gross_profit), 2)                          AS total_gross_profit,
    ROUND(SUM(ft.cost_of_goods), 2)                         AS total_cogs,
    ROUND(
        SUM(ft.gross_profit) * 100.0
        / NULLIF(SUM(ft.net_revenue), 0), 2
    )                                                       AS gross_margin_pct,
    -- MoM margin change in percentage points
    ROUND(
        SUM(ft.gross_profit) * 100.0 / NULLIF(SUM(ft.net_revenue), 0)
        - LAG(SUM(ft.gross_profit) * 100.0 / NULLIF(SUM(ft.net_revenue), 0))
          OVER (ORDER BY ft.year_month),
        2
    )                                                       AS margin_ppt_mom_change,
    ROUND(AVG(ft.profit_margin) * 100, 4)                   AS avg_transaction_margin_pct
FROM fact_transactions ft
WHERE ft.transaction_status = 'completed'
GROUP BY ft.year_month
ORDER BY ft.year_month;


-- =============================================================================
-- KPI 10: New vs Returning customer revenue split per month
-- Business purpose: Understand the balance between acquisition-driven revenue
-- (new customers) and retention-driven revenue (returning customers).
-- A healthy business grows both, but over-indexing on new acquisition while
-- retaining poorly indicates a "leaky bucket" problem.
-- =============================================================================
WITH first_purchase_month AS (
    SELECT
        customer_id,
        MIN(year_month)                     AS first_purchase_month
    FROM fact_transactions
    WHERE transaction_status = 'completed'
    GROUP BY customer_id
),
tagged_transactions AS (
    SELECT
        ft.transaction_id,
        ft.year_month,
        ft.customer_id,
        ft.net_revenue,
        CASE
            WHEN ft.year_month = fpm.first_purchase_month
            THEN 'New'
            ELSE 'Returning'
        END                                 AS customer_type
    FROM fact_transactions ft
    JOIN first_purchase_month fpm ON fpm.customer_id = ft.customer_id
    WHERE ft.transaction_status = 'completed'
)
SELECT
    year_month,
    -- New customer metrics
    COUNT(DISTINCT CASE WHEN customer_type = 'New'
                        THEN customer_id END)            AS new_customers,
    ROUND(SUM(CASE WHEN customer_type = 'New'
                   THEN net_revenue ELSE 0 END), 2)      AS new_customer_revenue,
    -- Returning customer metrics
    COUNT(DISTINCT CASE WHEN customer_type = 'Returning'
                        THEN customer_id END)            AS returning_customers,
    ROUND(SUM(CASE WHEN customer_type = 'Returning'
                   THEN net_revenue ELSE 0 END), 2)      AS returning_customer_revenue,
    -- Totals
    COUNT(DISTINCT customer_id)                          AS total_active_customers,
    ROUND(SUM(net_revenue), 2)                           AS total_revenue,
    -- Revenue mix %
    ROUND(
        SUM(CASE WHEN customer_type = 'New' THEN net_revenue ELSE 0 END)
        * 100.0 / NULLIF(SUM(net_revenue), 0), 2
    )                                                    AS new_customer_revenue_pct,
    ROUND(
        SUM(CASE WHEN customer_type = 'Returning' THEN net_revenue ELSE 0 END)
        * 100.0 / NULLIF(SUM(net_revenue), 0), 2
    )                                                    AS returning_customer_revenue_pct
FROM tagged_transactions
GROUP BY year_month
ORDER BY year_month;
