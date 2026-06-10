-- ============================================================================
--  Customer Churn — SQL Analysis  (PostgreSQL; runs on SQLite too)
--  Table: customers(customer_id, tenure_months, contract_type, payment_method,
--    internet_service, monthly_charges, total_charges, support_calls,
--    num_addon_services, is_senior, has_partner, churn)
-- ============================================================================

-- Schema (load data/customers.csv into this)
DROP TABLE IF EXISTS customers;
CREATE TABLE customers (
    customer_id        VARCHAR(12) PRIMARY KEY,
    tenure_months      INTEGER,
    contract_type      VARCHAR(20),
    payment_method     VARCHAR(20),
    internet_service   VARCHAR(12),
    monthly_charges    NUMERIC(8,2),
    total_charges      NUMERIC(10,2),
    support_calls      INTEGER,
    num_addon_services INTEGER,
    is_senior          SMALLINT,
    has_partner        SMALLINT,
    churn              SMALLINT
);
-- \copy customers FROM 'data/customers.csv' WITH (FORMAT csv, HEADER true);

-- Q1. Overall churn rate
SELECT COUNT(*) AS customers,
       SUM(churn) AS churned,
       ROUND(100.0*SUM(churn)/COUNT(*),2) AS churn_rate_pct
FROM customers;

-- Q2. Churn by contract type (biggest structural driver)
SELECT contract_type, COUNT(*) AS customers,
       ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers GROUP BY contract_type ORDER BY churn_rate_pct DESC;

-- Q3. Churn by payment method
SELECT payment_method, COUNT(*) AS customers,
       ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers GROUP BY payment_method ORDER BY churn_rate_pct DESC;

-- Q4. Churn by tenure bucket (retention curve)
SELECT CASE WHEN tenure_months<=6 THEN '0-6'
            WHEN tenure_months<=12 THEN '7-12'
            WHEN tenure_months<=24 THEN '13-24'
            WHEN tenure_months<=48 THEN '25-48' ELSE '49+' END AS tenure_band,
       COUNT(*) AS customers, ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers GROUP BY 1 ORDER BY MIN(tenure_months);

-- Q5. Support calls vs churn (service-quality signal)
SELECT support_calls, COUNT(*) AS customers,
       ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers GROUP BY support_calls ORDER BY support_calls;

-- Q6. Monthly-charges quintile vs churn (window NTILE)
WITH q AS (SELECT *, NTILE(5) OVER (ORDER BY monthly_charges) AS charge_q FROM customers)
SELECT charge_q, ROUND(MIN(monthly_charges),2) AS min_chg,
       ROUND(MAX(monthly_charges),2) AS max_chg,
       ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM q GROUP BY charge_q ORDER BY charge_q;

-- Q7. Add-on services vs churn (stickiness)
SELECT num_addon_services, COUNT(*) AS customers,
       ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers GROUP BY num_addon_services ORDER BY num_addon_services;

-- Q8. High-value churners (revenue at risk)
SELECT customer_id, tenure_months, monthly_charges, total_charges, contract_type
FROM customers WHERE churn=1
ORDER BY monthly_charges DESC LIMIT 50;

-- Q9. Revenue at risk by segment (monthly $ leaving)
SELECT contract_type,
       ROUND(SUM(CASE WHEN churn=1 THEN monthly_charges ELSE 0 END),2) AS monthly_revenue_at_risk,
       ROUND(100.0*SUM(CASE WHEN churn=1 THEN monthly_charges ELSE 0 END)
             /SUM(monthly_charges),2) AS pct_of_segment_revenue
FROM customers GROUP BY contract_type ORDER BY monthly_revenue_at_risk DESC;

-- Q10. Highest-risk cohort: new + month-to-month + electronic check
SELECT COUNT(*) AS customers, ROUND(100.0*AVG(churn),2) AS churn_rate_pct
FROM customers
WHERE tenure_months<=6 AND contract_type='Month-to-month'
      AND payment_method='Electronic check';
