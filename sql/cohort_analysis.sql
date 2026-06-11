-- =============================================================================
-- cohort_analysis.sql
-- Business Intelligence Pipeline — Cohort & Retention Analysis
-- 5 cohort queries: acquisition cohort table, cohort revenue, retention rate,
-- churn detection, and re-activation identification
-- Compatible with SQLite and PostgreSQL
-- =============================================================================


-- =============================================================================
-- Query 1: Monthly acquisition cohort retention table
-- Business purpose: Classic cohort analysis showing what % of customers in each
-- signup-month cohort made at least one purchase in months 0, 1, 2, 3, 6, and 12
-- after signup. Reveals which cohorts retained best over time.
-- =============================================================================
WITH cohort_base AS (
    -- Assign each customer to a cohort based on their signup month
    SELECT
        c.customer_id,
        -- Normalise signup date to first day of month for cohort grouping
        c.signup_date,
        -- SQLite-compatible: use strftime; PostgreSQL: DATE_TRUNC('month', signup_date)
        strftime('%Y-%m', c.signup_date)    AS cohort_month
    FROM dim_customers c
),
customer_purchases AS (
    -- For each completed transaction, compute how many months after signup it occurred
    SELECT
        ft.customer_id,
        ft.transaction_date,
        ft.year_month                       AS purchase_month,
        cb.cohort_month,
        -- Month offset: purchase_month minus cohort_month in months
        -- SQLite: cast year/month arithmetic manually
        (
            CAST(strftime('%Y', ft.transaction_date) AS INTEGER) * 12
            + CAST(strftime('%m', ft.transaction_date) AS INTEGER)
        ) - (
            CAST(substr(cb.cohort_month, 1, 4) AS INTEGER) * 12
            + CAST(substr(cb.cohort_month, 6, 2) AS INTEGER)
        )                                   AS months_since_signup
    FROM fact_transactions ft
    JOIN cohort_base cb ON cb.customer_id = ft.customer_id
    WHERE ft.transaction_status = 'completed'
),
cohort_sizes AS (
    -- Count total customers per cohort month
    SELECT
        cohort_month,
        COUNT(DISTINCT customer_id)         AS cohort_size
    FROM cohort_base
    GROUP BY cohort_month
),
cohort_activity AS (
    -- Count distinct active customers per cohort per month-offset bucket
    SELECT
        cohort_month,
        months_since_signup,
        COUNT(DISTINCT customer_id)         AS active_customers
    FROM customer_purchases
    WHERE months_since_signup IN (0, 1, 2, 3, 6, 12)
    GROUP BY cohort_month, months_since_signup
)
SELECT
    ca.cohort_month,
    cs.cohort_size,
    -- Month 0: conversion rate (signed up AND purchased in first month)
    MAX(CASE WHEN ca.months_since_signup = 0
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_0_pct,
    MAX(CASE WHEN ca.months_since_signup = 1
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_1_pct,
    MAX(CASE WHEN ca.months_since_signup = 2
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_2_pct,
    MAX(CASE WHEN ca.months_since_signup = 3
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_3_pct,
    MAX(CASE WHEN ca.months_since_signup = 6
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_6_pct,
    MAX(CASE WHEN ca.months_since_signup = 12
             THEN ROUND(ca.active_customers * 100.0 / cs.cohort_size, 1) END) AS month_12_pct
FROM cohort_activity ca
JOIN cohort_sizes cs ON cs.cohort_month = ca.cohort_month
GROUP BY ca.cohort_month, cs.cohort_size
ORDER BY ca.cohort_month;


-- =============================================================================
-- Query 2: Cohort revenue — average revenue per cohort member by cohort age
-- Business purpose: Understand whether newer cohorts monetise better or worse
-- than older cohorts at the same stage of their lifecycle. Use to validate
-- product improvements and pricing changes across cohorts.
-- =============================================================================
WITH cohort_base AS (
    SELECT
        c.customer_id,
        strftime('%Y-%m', c.signup_date)    AS cohort_month
    FROM dim_customers c
),
cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(DISTINCT customer_id)         AS cohort_size
    FROM cohort_base
    GROUP BY cohort_month
),
purchase_revenue AS (
    SELECT
        ft.customer_id,
        cb.cohort_month,
        (
            CAST(strftime('%Y', ft.transaction_date) AS INTEGER) * 12
            + CAST(strftime('%m', ft.transaction_date) AS INTEGER)
        ) - (
            CAST(substr(cb.cohort_month, 1, 4) AS INTEGER) * 12
            + CAST(substr(cb.cohort_month, 6, 2) AS INTEGER)
        )                                   AS months_since_signup,
        ft.net_revenue
    FROM fact_transactions ft
    JOIN cohort_base cb ON cb.customer_id = ft.customer_id
    WHERE ft.transaction_status = 'completed'
)
SELECT
    pr.cohort_month,
    cs.cohort_size,
    pr.months_since_signup,
    COUNT(DISTINCT pr.customer_id)                          AS active_customers,
    ROUND(SUM(pr.net_revenue), 2)                           AS cohort_revenue,
    ROUND(SUM(pr.net_revenue) / cs.cohort_size, 2)         AS avg_revenue_per_cohort_member,
    ROUND(SUM(pr.net_revenue) / COUNT(DISTINCT pr.customer_id), 2) AS avg_revenue_per_active_customer
FROM purchase_revenue pr
JOIN cohort_sizes cs ON cs.cohort_month = pr.cohort_month
WHERE pr.months_since_signup BETWEEN 0 AND 24
GROUP BY pr.cohort_month, cs.cohort_size, pr.months_since_signup
ORDER BY pr.cohort_month, pr.months_since_signup;


-- =============================================================================
-- Query 3: Month-over-month retention rate by cohort using window functions
-- Business purpose: Track whether retention is improving (product/UX changes)
-- or declining (market saturation, competition). Each row shows how many
-- customers from cohort C were active in month M vs month M-1.
-- =============================================================================
WITH cohort_base AS (
    SELECT
        c.customer_id,
        strftime('%Y-%m', c.signup_date)    AS cohort_month
    FROM dim_customers c
),
monthly_activity AS (
    -- One row per (cohort, purchase_month, customer)
    SELECT DISTINCT
        cb.cohort_month,
        ft.year_month                       AS activity_month,
        ft.customer_id
    FROM fact_transactions ft
    JOIN cohort_base cb ON cb.customer_id = ft.customer_id
    WHERE ft.transaction_status = 'completed'
),
monthly_cohort_counts AS (
    SELECT
        cohort_month,
        activity_month,
        COUNT(DISTINCT customer_id)         AS active_customers
    FROM monthly_activity
    GROUP BY cohort_month, activity_month
),
with_lag AS (
    SELECT
        cohort_month,
        activity_month,
        active_customers,
        LAG(active_customers) OVER (
            PARTITION BY cohort_month
            ORDER BY activity_month
        )                                   AS prev_month_customers
    FROM monthly_cohort_counts
)
SELECT
    cohort_month,
    activity_month,
    active_customers,
    prev_month_customers,
    CASE
        WHEN prev_month_customers IS NULL OR prev_month_customers = 0 THEN NULL
        ELSE ROUND(active_customers * 100.0 / prev_month_customers, 2)
    END                                     AS retention_rate_pct,
    CASE
        WHEN prev_month_customers IS NULL THEN NULL
        ELSE active_customers - prev_month_customers
    END                                     AS net_change
FROM with_lag
ORDER BY cohort_month, activity_month;


-- =============================================================================
-- Query 4: Churn analysis — customers inactive for 90+ days as of latest data
-- Business purpose: Build the at-risk audience for win-back campaigns.
-- A customer is "churned" if their most recent completed transaction was
-- more than 90 days before the latest transaction date in the dataset.
-- =============================================================================
WITH latest_date AS (
    -- Determine the most recent date in the dataset
    SELECT MAX(transaction_date) AS max_date
    FROM fact_transactions
    WHERE transaction_status = 'completed'
),
last_purchase AS (
    SELECT
        ft.customer_id,
        MAX(ft.transaction_date)            AS last_purchase_date,
        COUNT(ft.transaction_id)            AS total_orders,
        ROUND(SUM(ft.net_revenue), 2)       AS total_revenue,
        ROUND(AVG(ft.net_revenue), 2)       AS avg_order_value
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
    GROUP BY ft.customer_id
)
SELECT
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.country,
    c.customer_segment,
    c.channel_acquisition,
    c.signup_date,
    lp.last_purchase_date,
    -- Days since last purchase relative to latest data date
    CAST(julianday(ld.max_date) - julianday(lp.last_purchase_date) AS INTEGER)
                                            AS days_since_last_purchase,
    lp.total_orders,
    lp.total_revenue,
    lp.avg_order_value,
    -- Risk tier based on inactivity duration
    CASE
        WHEN CAST(julianday(ld.max_date) - julianday(lp.last_purchase_date) AS INTEGER) >= 180
            THEN 'High Risk (180+ days)'
        WHEN CAST(julianday(ld.max_date) - julianday(lp.last_purchase_date) AS INTEGER) >= 90
            THEN 'Churned (90-179 days)'
        ELSE 'Active'
    END                                     AS churn_risk_tier
FROM last_purchase lp
JOIN dim_customers c ON c.customer_id = lp.customer_id
CROSS JOIN latest_date ld
WHERE
    CAST(julianday(ld.max_date) - julianday(lp.last_purchase_date) AS INTEGER) >= 90
ORDER BY days_since_last_purchase DESC;


-- =============================================================================
-- Query 5: Re-activation analysis — churned customers who came back
-- Business purpose: Quantify win-back campaign effectiveness and identify
-- what brought customers back. A re-activation is defined as a purchase that
-- follows a gap of 90+ days since the previous purchase.
-- =============================================================================
WITH customer_transactions AS (
    SELECT
        ft.customer_id,
        ft.transaction_id,
        ft.transaction_date,
        ft.net_revenue,
        ft.year_month,
        -- Previous transaction date for the same customer
        LAG(ft.transaction_date) OVER (
            PARTITION BY ft.customer_id
            ORDER BY ft.transaction_date
        )                                   AS prev_transaction_date
    FROM fact_transactions ft
    WHERE ft.transaction_status = 'completed'
),
reactivations AS (
    -- A reactivation occurs when gap from previous purchase >= 90 days
    -- but there IS a previous purchase (not first purchase)
    SELECT
        ct.customer_id,
        ct.transaction_id,
        ct.transaction_date                 AS reactivation_date,
        ct.net_revenue                      AS reactivation_revenue,
        ct.prev_transaction_date,
        CAST(julianday(ct.transaction_date) - julianday(ct.prev_transaction_date) AS INTEGER)
                                            AS gap_days
    FROM customer_transactions ct
    WHERE
        ct.prev_transaction_date IS NOT NULL
        AND CAST(julianday(ct.transaction_date) - julianday(ct.prev_transaction_date) AS INTEGER) >= 90
),
reactivation_summary AS (
    SELECT
        customer_id,
        COUNT(*) AS reactivation_count,
        MIN(reactivation_date)  AS first_reactivation_date,
        MAX(reactivation_date)  AS last_reactivation_date,
        ROUND(SUM(reactivation_revenue), 2) AS total_reactivation_revenue,
        ROUND(AVG(gap_days), 0) AS avg_gap_days
    FROM reactivations
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.customer_segment,
    c.channel_acquisition,
    c.country,
    rs.reactivation_count,
    rs.first_reactivation_date,
    rs.last_reactivation_date,
    rs.avg_gap_days,
    rs.total_reactivation_revenue
FROM reactivation_summary rs
JOIN dim_customers c ON c.customer_id = rs.customer_id
ORDER BY rs.total_reactivation_revenue DESC;
