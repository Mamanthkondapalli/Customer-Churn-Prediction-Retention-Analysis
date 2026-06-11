-- =============================================================================
-- revenue_analysis.sql
-- Business Intelligence Pipeline — Executive Revenue Reporting
-- 12 queries covering top-line KPIs, trends, segmentation, and margin analysis
-- Compatible with SQLite and PostgreSQL
-- =============================================================================


-- =============================================================================
-- Query 1: Total revenue, orders, and Average Order Value by year
-- Business purpose: High-level annual performance summary for the board deck
-- =============================================================================
SELECT
    d.year,
    COUNT(ft.transaction_id)                                     AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)                                AS total_revenue,
    ROUND(SUM(ft.gross_revenue), 2)                              AS total_gross_revenue,
    ROUND(SUM(ft.net_revenue) * 1.0 / COUNT(ft.transaction_id), 2) AS avg_order_value,
    COUNT(DISTINCT ft.customer_id)                               AS unique_customers
FROM fact_transactions ft
JOIN dim_date d ON d.date = ft.transaction_date
WHERE ft.transaction_status = 'completed'
GROUP BY d.year
ORDER BY d.year;


-- =============================================================================
-- Query 2: Monthly revenue trend with Month-over-Month (MoM) growth %
-- Business purpose: Identify revenue acceleration / deceleration trends
-- Uses LAG window function to calculate MoM delta
-- =============================================================================
WITH monthly AS (
    SELECT
        ft.year_month,
        ROUND(SUM(ft.net_revenue), 2) AS monthly_revenue,
        COUNT(ft.transaction_id)      AS monthly_orders
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.year_month
)
SELECT
    year_month,
    monthly_revenue,
    monthly_orders,
    LAG(monthly_revenue) OVER (ORDER BY year_month)             AS prev_month_revenue,
    CASE
        WHEN LAG(monthly_revenue) OVER (ORDER BY year_month) IS NULL
          OR LAG(monthly_revenue) OVER (ORDER BY year_month) = 0
        THEN NULL
        ELSE ROUND(
            (monthly_revenue - LAG(monthly_revenue) OVER (ORDER BY year_month))
            * 100.0
            / LAG(monthly_revenue) OVER (ORDER BY year_month),
            2
        )
    END                                                          AS mom_growth_pct
FROM monthly
ORDER BY year_month;


-- =============================================================================
-- Query 3: Revenue by product category with % of total
-- Business purpose: Understand revenue mix to inform product investment decisions
-- Window function computes category share without a subquery join
-- =============================================================================
WITH category_revenue AS (
    SELECT
        p.category,
        ROUND(SUM(ft.net_revenue), 2)  AS category_revenue,
        COUNT(ft.transaction_id)        AS category_orders
    FROM fact_transactions ft
    JOIN dim_products p ON p.product_id = ft.product_id
    WHERE ft.transaction_status = 'completed'
    GROUP BY p.category
)
SELECT
    category,
    category_revenue,
    category_orders,
    ROUND(
        category_revenue * 100.0 / SUM(category_revenue) OVER (),
        2
    )                                   AS pct_of_total_revenue,
    ROUND(
        category_orders * 100.0 / SUM(category_orders) OVER (),
        2
    )                                   AS pct_of_total_orders
FROM category_revenue
ORDER BY category_revenue DESC;


-- =============================================================================
-- Query 4: Revenue by country — Top 10
-- Business purpose: Geographic concentration analysis and market prioritisation
-- =============================================================================
SELECT
    c.country,
    COUNT(DISTINCT ft.customer_id)                AS unique_customers,
    COUNT(ft.transaction_id)                      AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)                 AS total_revenue,
    ROUND(SUM(ft.net_revenue) * 100.0
        / SUM(SUM(ft.net_revenue)) OVER (), 2)    AS pct_of_total_revenue,
    ROUND(SUM(ft.net_revenue) * 1.0
        / COUNT(ft.transaction_id), 2)            AS avg_order_value
FROM fact_transactions ft
JOIN dim_customers c ON c.customer_id = ft.customer_id
WHERE ft.transaction_status = 'completed'
GROUP BY c.country
ORDER BY total_revenue DESC
LIMIT 10;


-- =============================================================================
-- Query 5: Revenue by acquisition channel with ROI
-- Business purpose: Evaluate marketing spend efficiency per channel
-- ROI = net_revenue / total channel acquisition cost
-- Acquisition cost proxy = cost_per_acquisition × distinct customers from channel
-- =============================================================================
WITH channel_stats AS (
    SELECT
        ch.channel_id,
        ch.channel_name,
        ch.channel_type,
        ch.cost_per_acquisition,
        COUNT(DISTINCT ft.customer_id)           AS customers_acquired,
        COUNT(ft.transaction_id)                 AS total_orders,
        ROUND(SUM(ft.net_revenue), 2)            AS total_revenue
    FROM fact_transactions ft
    JOIN dim_channels ch ON ch.channel_id = ft.channel_id
    WHERE ft.transaction_status = 'completed'
    GROUP BY
        ch.channel_id,
        ch.channel_name,
        ch.channel_type,
        ch.cost_per_acquisition
)
SELECT
    channel_name,
    channel_type,
    customers_acquired,
    total_orders,
    total_revenue,
    ROUND(cost_per_acquisition * customers_acquired, 2)  AS total_acquisition_cost,
    CASE
        WHEN cost_per_acquisition * customers_acquired = 0 THEN NULL
        ELSE ROUND(
            total_revenue / (cost_per_acquisition * customers_acquired),
            2
        )
    END                                                  AS revenue_roi,
    ROUND(total_revenue / NULLIF(customers_acquired, 0), 2)  AS revenue_per_customer
FROM channel_stats
ORDER BY revenue_roi DESC;


-- =============================================================================
-- Query 6: Top 20 products by net revenue
-- Business purpose: Identify hero SKUs that anchor the product portfolio
-- =============================================================================
SELECT
    p.product_id,
    p.product_name,
    p.category,
    p.is_subscription,
    COUNT(ft.transaction_id)                   AS total_orders,
    SUM(ft.quantity)                           AS total_units_sold,
    ROUND(SUM(ft.net_revenue), 2)              AS total_revenue,
    ROUND(SUM(ft.gross_profit), 2)             AS total_gross_profit,
    ROUND(AVG(ft.profit_margin) * 100, 2)      AS avg_profit_margin_pct,
    ROUND(SUM(ft.net_revenue) * 100.0
        / SUM(SUM(ft.net_revenue)) OVER (), 2) AS pct_of_total_revenue
FROM fact_transactions ft
JOIN dim_products p ON p.product_id = ft.product_id
WHERE ft.transaction_status = 'completed'
GROUP BY
    p.product_id,
    p.product_name,
    p.category,
    p.is_subscription
ORDER BY total_revenue DESC
LIMIT 20;


-- =============================================================================
-- Query 7: Revenue by customer segment
-- Business purpose: Validate segment definitions and plan tiered retention effort
-- =============================================================================
SELECT
    c.customer_segment,
    COUNT(DISTINCT c.customer_id)              AS total_customers,
    COUNT(ft.transaction_id)                   AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)              AS total_revenue,
    ROUND(SUM(ft.net_revenue) * 1.0
        / COUNT(DISTINCT c.customer_id), 2)   AS revenue_per_customer,
    ROUND(SUM(ft.net_revenue) * 1.0
        / COUNT(ft.transaction_id), 2)        AS avg_order_value,
    ROUND(SUM(ft.net_revenue) * 100.0
        / SUM(SUM(ft.net_revenue)) OVER (), 2) AS pct_of_total_revenue
FROM fact_transactions ft
JOIN dim_customers c ON c.customer_id = ft.customer_id
WHERE ft.transaction_status = 'completed'
GROUP BY c.customer_segment
ORDER BY total_revenue DESC;


-- =============================================================================
-- Query 8: Weekend vs weekday revenue comparison
-- Business purpose: Inform campaign timing and staffing for customer support
-- =============================================================================
SELECT
    CASE WHEN d.is_weekend = 1 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
    COUNT(ft.transaction_id)                AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)           AS total_revenue,
    ROUND(AVG(ft.net_revenue), 2)           AS avg_order_value,
    COUNT(DISTINCT ft.customer_id)          AS unique_customers,
    -- Normalise by number of days to allow fair comparison
    COUNT(DISTINCT ft.transaction_date)     AS distinct_days,
    ROUND(SUM(ft.net_revenue) * 1.0
        / COUNT(DISTINCT ft.transaction_date), 2) AS revenue_per_day
FROM fact_transactions ft
JOIN dim_date d ON d.date = ft.transaction_date
WHERE ft.transaction_status = 'completed'
GROUP BY d.is_weekend
ORDER BY d.is_weekend;


-- =============================================================================
-- Query 9: Discount impact analysis
-- Business purpose: Quantify revenue leakage from promotional discounting
-- avg_discount_pct = weighted mean discount applied across all transactions
-- revenue_lost_to_discounts = estimated foregone revenue (gross - net)
-- =============================================================================
WITH discount_stats AS (
    SELECT
        ft.year_month,
        COUNT(ft.transaction_id)                             AS total_orders,
        COUNT(CASE WHEN ft.discount_pct > 0 THEN 1 END)     AS discounted_orders,
        ROUND(AVG(ft.discount_pct), 4)                       AS avg_discount_pct,
        ROUND(AVG(CASE WHEN ft.discount_pct > 0
                       THEN ft.discount_pct END), 4)         AS avg_discount_pct_when_applied,
        ROUND(SUM(ft.gross_revenue), 2)                      AS gross_revenue,
        ROUND(SUM(ft.net_revenue), 2)                        AS net_revenue,
        ROUND(SUM(ft.gross_revenue) - SUM(ft.net_revenue), 2) AS revenue_lost_to_discounts
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.year_month
)
SELECT
    year_month,
    total_orders,
    discounted_orders,
    ROUND(discounted_orders * 100.0 / total_orders, 2) AS pct_orders_discounted,
    avg_discount_pct,
    avg_discount_pct_when_applied,
    gross_revenue,
    net_revenue,
    revenue_lost_to_discounts,
    ROUND(revenue_lost_to_discounts * 100.0 / NULLIF(gross_revenue, 0), 2) AS discount_leakage_pct
FROM discount_stats
ORDER BY year_month;


-- =============================================================================
-- Query 10: Quarterly revenue with QoQ growth and YoY growth
-- Business purpose: Executive quarterly review — board-level cadence reporting
-- Uses CTEs to build a clean quarterly base before computing growth rates
-- =============================================================================
WITH quarterly AS (
    SELECT
        d.year,
        d.quarter,
        d.year || '-Q' || d.quarter                             AS year_quarter,
        ROUND(SUM(ft.net_revenue), 2)                           AS quarterly_revenue,
        COUNT(ft.transaction_id)                                 AS quarterly_orders,
        COUNT(DISTINCT ft.customer_id)                           AS quarterly_customers
    FROM fact_transactions ft
    JOIN dim_date d ON d.date = ft.transaction_date
    WHERE ft.transaction_status = 'completed'
    GROUP BY d.year, d.quarter
),
growth AS (
    SELECT
        year_quarter,
        year,
        quarter,
        quarterly_revenue,
        quarterly_orders,
        quarterly_customers,
        LAG(quarterly_revenue, 1) OVER (ORDER BY year, quarter) AS prev_quarter_revenue,
        LAG(quarterly_revenue, 4) OVER (ORDER BY year, quarter) AS same_quarter_last_year
    FROM quarterly
)
SELECT
    year_quarter,
    quarterly_revenue,
    quarterly_orders,
    quarterly_customers,
    prev_quarter_revenue,
    CASE
        WHEN prev_quarter_revenue IS NULL OR prev_quarter_revenue = 0 THEN NULL
        ELSE ROUND(
            (quarterly_revenue - prev_quarter_revenue) * 100.0 / prev_quarter_revenue, 2
        )
    END                            AS qoq_growth_pct,
    same_quarter_last_year,
    CASE
        WHEN same_quarter_last_year IS NULL OR same_quarter_last_year = 0 THEN NULL
        ELSE ROUND(
            (quarterly_revenue - same_quarter_last_year) * 100.0 / same_quarter_last_year, 2
        )
    END                            AS yoy_growth_pct
FROM growth
ORDER BY year, quarter;


-- =============================================================================
-- Query 11: Revenue seasonality by day of week
-- Business purpose: Identify high-revenue days to inform promotional scheduling
-- =============================================================================
SELECT
    d.day_of_week,
    d.day_name,
    COUNT(ft.transaction_id)                              AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)                         AS total_revenue,
    ROUND(AVG(ft.net_revenue), 2)                         AS avg_order_value,
    COUNT(DISTINCT ft.transaction_date)                   AS distinct_days,
    ROUND(SUM(ft.net_revenue) * 1.0
        / COUNT(DISTINCT ft.transaction_date), 2)         AS avg_daily_revenue,
    ROUND(
        SUM(ft.net_revenue) * 100.0
        / SUM(SUM(ft.net_revenue)) OVER (), 2
    )                                                     AS pct_of_total_revenue
FROM fact_transactions ft
JOIN dim_date d ON d.date = ft.transaction_date
WHERE ft.transaction_status = 'completed'
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;


-- =============================================================================
-- Query 12: Product category margin analysis
-- Business purpose: Identify highest-margin categories to guide product mix strategy
-- =============================================================================
SELECT
    p.category,
    COUNT(DISTINCT p.product_id)                AS distinct_products,
    COUNT(ft.transaction_id)                    AS total_orders,
    ROUND(SUM(ft.net_revenue), 2)               AS total_net_revenue,
    ROUND(SUM(ft.gross_profit), 2)              AS total_gross_profit,
    ROUND(SUM(ft.cost_of_goods), 2)             AS total_cogs,
    ROUND(AVG(ft.profit_margin) * 100, 4)       AS avg_profit_margin_pct,
    ROUND(
        SUM(ft.gross_profit) * 100.0
        / NULLIF(SUM(ft.net_revenue), 0), 2
    )                                           AS blended_margin_pct,
    RANK() OVER (ORDER BY AVG(ft.profit_margin) DESC) AS margin_rank
FROM fact_transactions ft
JOIN dim_products p ON p.product_id = ft.product_id
WHERE ft.transaction_status = 'completed'
GROUP BY p.category
ORDER BY avg_profit_margin_pct DESC;
