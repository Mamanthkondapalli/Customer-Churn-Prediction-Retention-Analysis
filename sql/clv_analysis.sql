-- =============================================================================
-- clv_analysis.sql
-- Business Intelligence Pipeline — Customer Lifetime Value Analysis
-- 6 CLV queries: historical CLV, RFM segmentation, predicted CLV, CLV by
-- channel, CLV by cohort, and Pareto/80-20 concentration analysis
-- Compatible with SQLite and PostgreSQL
-- =============================================================================


-- =============================================================================
-- Query 1: Historical CLV — per-customer purchase history summary
-- Business purpose: Establish each customer's observed lifetime value to date.
-- Metrics: total revenue, order count, months active, avg monthly revenue,
-- avg order value — all scoped to completed transactions only.
-- =============================================================================
WITH customer_activity AS (
    SELECT
        ft.customer_id,
        COUNT(ft.transaction_id)                    AS total_orders,
        ROUND(SUM(ft.net_revenue), 2)               AS total_revenue,
        MIN(ft.transaction_date)                    AS first_purchase_date,
        MAX(ft.transaction_date)                    AS last_purchase_date,
        -- Months active = difference between first and last purchase in months + 1
        MAX(
            1,
            (
                CAST(strftime('%Y', MAX(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MAX(ft.transaction_date)) AS INTEGER)
            ) - (
                CAST(strftime('%Y', MIN(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MIN(ft.transaction_date)) AS INTEGER)
            ) + 1
        )                                           AS months_active
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
)
SELECT
    c.customer_id,
    c.first_name,
    c.last_name,
    c.customer_segment,
    c.channel_acquisition,
    c.country,
    c.signup_date,
    ca.total_orders,
    ca.total_revenue,
    ca.first_purchase_date,
    ca.last_purchase_date,
    ca.months_active,
    ROUND(ca.total_revenue / ca.months_active, 2)           AS avg_monthly_revenue,
    ROUND(ca.total_revenue / ca.total_orders, 2)            AS avg_order_value,
    -- Rank customers by total revenue within their segment
    RANK() OVER (
        PARTITION BY c.customer_segment
        ORDER BY ca.total_revenue DESC
    )                                                       AS revenue_rank_in_segment
FROM customer_activity ca
JOIN dim_customers c ON c.customer_id = ca.customer_id
ORDER BY ca.total_revenue DESC;


-- =============================================================================
-- Query 2: RFM Segmentation with NTILE scoring
-- Business purpose: Identify high-value customers vs at-risk customers using
-- the classic Recency-Frequency-Monetary framework. Quintile scores (1-5) are
-- assigned per dimension. Combined label maps to actionable CRM segments.
-- =============================================================================
WITH latest_date AS (
    SELECT MAX(transaction_date) AS max_date
    FROM fact_transactions
    WHERE transaction_status = 'completed'
),
rfm_raw AS (
    SELECT
        ft.customer_id,
        -- Recency: days since last purchase (lower = more recent)
        CAST(julianday(ld.max_date) - julianday(MAX(ft.transaction_date)) AS INTEGER)
                                            AS recency_days,
        -- Frequency: number of completed transactions
        COUNT(ft.transaction_id)            AS frequency,
        -- Monetary: total net revenue
        ROUND(SUM(ft.net_revenue), 2)       AS monetary
    FROM fact_transactions ft
    CROSS JOIN latest_date ld
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
),
rfm_scored AS (
    SELECT
        customer_id,
        recency_days,
        frequency,
        monetary,
        -- R score: 5 = most recent (lowest recency_days), 1 = least recent
        -- NTILE 1 = longest ago; invert so 5 = best
        6 - NTILE(5) OVER (ORDER BY recency_days DESC)  AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC)          AS f_score,
        NTILE(5) OVER (ORDER BY monetary ASC)           AS m_score
    FROM rfm_raw
)
SELECT
    rs.customer_id,
    c.first_name,
    c.last_name,
    c.customer_segment,
    c.channel_acquisition,
    rs.recency_days,
    rs.frequency,
    rs.monetary,
    rs.r_score,
    rs.f_score,
    rs.m_score,
    -- Combined RFM score string for easy filtering
    CAST(rs.r_score AS TEXT) || CAST(rs.f_score AS TEXT) || CAST(rs.m_score AS TEXT)
                                            AS rfm_score,
    -- Weighted composite score (recency and frequency weighted more)
    ROUND((rs.r_score * 0.4 + rs.f_score * 0.35 + rs.m_score * 0.25), 2)
                                            AS weighted_rfm_score,
    -- Segment labels based on RFM combination
    CASE
        WHEN rs.r_score >= 4 AND rs.f_score >= 4 AND rs.m_score >= 4
            THEN 'Champions'
        WHEN rs.r_score >= 3 AND rs.f_score >= 4
            THEN 'Loyal Customers'
        WHEN rs.r_score >= 4 AND rs.f_score <= 2
            THEN 'Recent Customers'
        WHEN rs.r_score >= 3 AND rs.f_score >= 3 AND rs.m_score >= 3
            THEN 'Potential Loyalists'
        WHEN rs.r_score >= 4 AND rs.m_score >= 3
            THEN 'Promising'
        WHEN rs.r_score = 3 AND rs.f_score <= 2
            THEN 'Need Attention'
        WHEN rs.r_score <= 2 AND rs.f_score >= 3 AND rs.m_score >= 3
            THEN 'At Risk'
        WHEN rs.r_score <= 2 AND rs.f_score >= 4 AND rs.m_score >= 4
            THEN 'Cant Lose Them'
        WHEN rs.r_score <= 2 AND rs.f_score <= 2
            THEN 'Hibernating'
        WHEN rs.r_score = 1 AND rs.f_score = 1
            THEN 'Lost'
        ELSE 'About to Sleep'
    END                                     AS rfm_segment
FROM rfm_scored rs
JOIN dim_customers c ON c.customer_id = rs.customer_id
ORDER BY weighted_rfm_score DESC;


-- =============================================================================
-- Query 3: Predicted CLV — simple avg_monthly_revenue × predicted_lifetime model
-- Business purpose: Forecast forward-looking lifetime value using segment-based
-- lifetime assumptions (Premium=24mo, Standard=12mo, Trial=6mo). Useful for
-- budgeting, CAC payback modelling, and tiering retention investment.
-- =============================================================================
WITH customer_activity AS (
    SELECT
        ft.customer_id,
        COUNT(ft.transaction_id)                    AS total_orders,
        ROUND(SUM(ft.net_revenue), 2)               AS total_revenue,
        MIN(ft.transaction_date)                    AS first_purchase_date,
        MAX(ft.transaction_date)                    AS last_purchase_date,
        MAX(
            1,
            (
                CAST(strftime('%Y', MAX(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MAX(ft.transaction_date)) AS INTEGER)
            ) - (
                CAST(strftime('%Y', MIN(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MIN(ft.transaction_date)) AS INTEGER)
            ) + 1
        )                                           AS months_active
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
),
customer_metrics AS (
    SELECT
        ca.customer_id,
        ca.total_revenue,
        ca.total_orders,
        ca.months_active,
        ROUND(ca.total_revenue / ca.months_active, 2) AS avg_monthly_revenue,
        -- Segment-based predicted lifetime in months
        CASE c.customer_segment
            WHEN 'Premium'  THEN 24
            WHEN 'Standard' THEN 12
            WHEN 'Trial'    THEN 6
            ELSE 12  -- default fallback
        END                                         AS predicted_lifetime_months,
        c.customer_segment,
        c.channel_acquisition,
        c.country
    FROM customer_activity ca
    JOIN dim_customers c ON c.customer_id = ca.customer_id
)
SELECT
    cm.customer_id,
    cm.customer_segment,
    cm.channel_acquisition,
    cm.country,
    cm.total_orders,
    cm.total_revenue                                AS historical_clv,
    cm.avg_monthly_revenue,
    cm.months_active,
    cm.predicted_lifetime_months,
    -- Predicted CLV = avg monthly revenue × predicted remaining lifetime
    -- Remaining lifetime = max(0, predicted - already active)
    ROUND(
        cm.avg_monthly_revenue
        * MAX(0, cm.predicted_lifetime_months - cm.months_active),
        2
    )                                               AS predicted_remaining_clv,
    -- Total CLV = historical + predicted remaining
    ROUND(
        cm.total_revenue
        + cm.avg_monthly_revenue
          * MAX(0, cm.predicted_lifetime_months - cm.months_active),
        2
    )                                               AS total_predicted_clv
FROM customer_metrics cm
ORDER BY total_predicted_clv DESC;


-- =============================================================================
-- Query 4: CLV by acquisition channel
-- Business purpose: Determine which marketing channels acquire the highest-value
-- customers. Informs budget allocation decisions and channel ROI calculations.
-- =============================================================================
WITH customer_clv AS (
    SELECT
        ft.customer_id,
        ROUND(SUM(ft.net_revenue), 2)               AS total_revenue,
        COUNT(ft.transaction_id)                    AS total_orders,
        MAX(
            1,
            (
                CAST(strftime('%Y', MAX(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MAX(ft.transaction_date)) AS INTEGER)
            ) - (
                CAST(strftime('%Y', MIN(ft.transaction_date)) AS INTEGER) * 12
                + CAST(strftime('%m', MIN(ft.transaction_date)) AS INTEGER)
            ) + 1
        )                                           AS months_active
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
)
SELECT
    c.channel_acquisition,
    COUNT(DISTINCT c.customer_id)                   AS total_customers,
    ROUND(AVG(cc.total_revenue), 2)                 AS avg_clv,
    ROUND(MIN(cc.total_revenue), 2)                 AS min_clv,
    ROUND(MAX(cc.total_revenue), 2)                 AS max_clv,
    ROUND(SUM(cc.total_revenue), 2)                 AS total_revenue,
    ROUND(AVG(cc.total_orders), 2)                  AS avg_orders_per_customer,
    ROUND(AVG(cc.months_active), 1)                 AS avg_months_active,
    ROUND(AVG(cc.total_revenue / cc.months_active), 2) AS avg_monthly_revenue,
    -- CLV rank among channels
    RANK() OVER (ORDER BY AVG(cc.total_revenue) DESC) AS clv_rank
FROM dim_customers c
JOIN customer_clv cc ON cc.customer_id = c.customer_id
GROUP BY c.channel_acquisition
ORDER BY avg_clv DESC;


-- =============================================================================
-- Query 5: CLV by acquisition cohort (quarterly)
-- Business purpose: Understand whether product and pricing improvements over time
-- are translating into higher-value cohorts. Shows average CLV for customers
-- who joined in each calendar quarter.
-- =============================================================================
WITH cohort_label AS (
    SELECT
        c.customer_id,
        c.signup_date,
        -- Quarterly cohort label e.g. 2023-Q1
        CAST(strftime('%Y', c.signup_date) AS TEXT) || '-Q'
        || CAST(((CAST(strftime('%m', c.signup_date) AS INTEGER) - 1) / 3) + 1 AS TEXT)
                                            AS signup_quarter
    FROM dim_customers c
),
customer_clv AS (
    SELECT
        ft.customer_id,
        ROUND(SUM(ft.net_revenue), 2)               AS total_revenue,
        COUNT(ft.transaction_id)                    AS total_orders,
        MIN(ft.transaction_date)                    AS first_purchase_date
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
)
SELECT
    cl.signup_quarter,
    COUNT(DISTINCT cl.customer_id)                  AS cohort_size,
    COUNT(DISTINCT cc.customer_id)                  AS customers_with_purchase,
    ROUND(
        COUNT(DISTINCT cc.customer_id) * 100.0
        / COUNT(DISTINCT cl.customer_id), 2
    )                                               AS purchase_conversion_pct,
    ROUND(AVG(COALESCE(cc.total_revenue, 0)), 2)    AS avg_clv_all_customers,
    ROUND(AVG(cc.total_revenue), 2)                 AS avg_clv_buyers_only,
    ROUND(SUM(COALESCE(cc.total_revenue, 0)), 2)    AS total_cohort_revenue,
    ROUND(AVG(cc.total_orders), 2)                  AS avg_orders_per_buyer
FROM cohort_label cl
LEFT JOIN customer_clv cc ON cc.customer_id = cl.customer_id
GROUP BY cl.signup_quarter
ORDER BY cl.signup_quarter;


-- =============================================================================
-- Query 6: Pareto / 80-20 revenue concentration analysis
-- Business purpose: Determine what percentage of customers generate 80% of
-- revenue — a classic Pareto check. Uses running totals (window function) to
-- identify the precise top-N% of customers that account for the majority of
-- revenue. Useful for deciding which customers to invest in retention for.
-- =============================================================================
WITH customer_revenue AS (
    SELECT
        ft.customer_id,
        ROUND(SUM(ft.net_revenue), 2)               AS total_revenue
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
),
ranked AS (
    SELECT
        customer_id,
        total_revenue,
        -- Running cumulative revenue (highest first)
        SUM(total_revenue) OVER (
            ORDER BY total_revenue DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                           AS running_total,
        SUM(total_revenue) OVER ()                  AS grand_total,
        ROW_NUMBER() OVER (ORDER BY total_revenue DESC) AS rank_by_revenue,
        COUNT(*) OVER ()                            AS total_customers
    FROM customer_revenue
),
pareto AS (
    SELECT
        *,
        ROUND(running_total * 100.0 / grand_total, 4) AS cumulative_revenue_pct,
        ROUND(rank_by_revenue * 100.0 / total_customers, 4) AS cumulative_customer_pct
    FROM ranked
)
SELECT
    customer_id,
    total_revenue,
    rank_by_revenue,
    total_customers,
    cumulative_revenue_pct,
    cumulative_customer_pct,
    -- Flag customers that fall in the top revenue tier
    CASE
        WHEN cumulative_revenue_pct <= 80 THEN 'Top 80% Revenue Contributors'
        ELSE 'Remaining 20% Revenue'
    END                                             AS pareto_tier
FROM pareto
ORDER BY rank_by_revenue;
