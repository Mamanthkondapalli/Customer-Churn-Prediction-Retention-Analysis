-- =============================================================================
-- schema.sql
-- Business Intelligence Pipeline — Star Schema DDL
-- Compatible with SQLite and PostgreSQL
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Dimension Tables
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id       INTEGER      NOT NULL,
    first_name        VARCHAR(100) NOT NULL,
    last_name         VARCHAR(100) NOT NULL,
    email             VARCHAR(255) NOT NULL,
    signup_date       DATE         NOT NULL,
    country           VARCHAR(100) NOT NULL,
    channel_acquisition VARCHAR(100) NOT NULL,
    customer_segment  VARCHAR(50)  NOT NULL,
    age_group         VARCHAR(50)  NOT NULL,
    PRIMARY KEY (customer_id)
);

CREATE TABLE IF NOT EXISTS dim_products (
    product_id    INTEGER       NOT NULL,
    product_name  VARCHAR(255)  NOT NULL,
    category      VARCHAR(100)  NOT NULL,
    unit_price    NUMERIC(12,2) NOT NULL,
    cost_price    NUMERIC(12,2) NOT NULL,
    is_subscription INTEGER     NOT NULL DEFAULT 0,  -- 0/1 boolean
    PRIMARY KEY (product_id)
);

CREATE TABLE IF NOT EXISTS dim_channels (
    channel_id           INTEGER       NOT NULL,
    channel_name         VARCHAR(100)  NOT NULL,
    channel_type         VARCHAR(100)  NOT NULL,
    cost_per_acquisition NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (channel_id)
);

CREATE TABLE IF NOT EXISTS dim_date (
    date          DATE        NOT NULL,
    year          INTEGER     NOT NULL,
    quarter       INTEGER     NOT NULL,
    month         INTEGER     NOT NULL,
    month_name    VARCHAR(20) NOT NULL,
    week_of_year  INTEGER     NOT NULL,
    day_of_week   INTEGER     NOT NULL,
    day_name      VARCHAR(20) NOT NULL,
    is_weekend    INTEGER     NOT NULL DEFAULT 0,  -- 0/1 boolean
    is_holiday    INTEGER     NOT NULL DEFAULT 0,  -- 0/1 boolean
    PRIMARY KEY (date)
);

CREATE TABLE IF NOT EXISTS fact_transactions (
    transaction_id     INTEGER       NOT NULL,
    customer_id        INTEGER       NOT NULL,
    product_id         INTEGER       NOT NULL,
    channel_id         INTEGER       NOT NULL,
    transaction_date   DATE          NOT NULL,
    quantity           INTEGER       NOT NULL,
    unit_price         NUMERIC(12,2) NOT NULL,
    discount_pct       NUMERIC(5,2)  NOT NULL DEFAULT 0,
    gross_revenue      NUMERIC(14,2) NOT NULL,
    net_revenue        NUMERIC(14,2) NOT NULL,
    transaction_status VARCHAR(50)   NOT NULL,
    is_first_purchase  INTEGER       NOT NULL DEFAULT 0,  -- 0/1 boolean
    cost_of_goods      NUMERIC(14,2) NOT NULL,
    gross_profit       NUMERIC(14,2) NOT NULL,
    profit_margin      NUMERIC(8,4)  NOT NULL,
    year_month         VARCHAR(7)    NOT NULL,  -- YYYY-MM
    customer_age_days  INTEGER       NOT NULL,
    ltv_to_date        NUMERIC(14,2) NOT NULL,
    PRIMARY KEY (transaction_id),
    FOREIGN KEY (customer_id)  REFERENCES dim_customers(customer_id),
    FOREIGN KEY (product_id)   REFERENCES dim_products(product_id),
    FOREIGN KEY (channel_id)   REFERENCES dim_channels(channel_id),
    FOREIGN KEY (transaction_date) REFERENCES dim_date(date)
);

-- -----------------------------------------------------------------------------
-- Indexes
-- -----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_fact_tx_date      ON fact_transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_fact_tx_customer  ON fact_transactions(customer_id);
CREATE INDEX IF NOT EXISTS idx_fact_tx_product   ON fact_transactions(product_id);
CREATE INDEX IF NOT EXISTS idx_fact_tx_status    ON fact_transactions(transaction_status);

-- Supporting indexes for common join/filter patterns
CREATE INDEX IF NOT EXISTS idx_fact_tx_year_month ON fact_transactions(year_month);
CREATE INDEX IF NOT EXISTS idx_dim_customers_signup ON dim_customers(signup_date);
CREATE INDEX IF NOT EXISTS idx_dim_customers_country ON dim_customers(country);
CREATE INDEX IF NOT EXISTS idx_dim_customers_segment ON dim_customers(customer_segment);

-- -----------------------------------------------------------------------------
-- Views
-- -----------------------------------------------------------------------------

-- View: completed transactions only (the most common analytical filter)
CREATE VIEW IF NOT EXISTS vw_completed_transactions AS
SELECT
    ft.transaction_id,
    ft.customer_id,
    ft.product_id,
    ft.channel_id,
    ft.transaction_date,
    ft.quantity,
    ft.unit_price,
    ft.discount_pct,
    ft.gross_revenue,
    ft.net_revenue,
    ft.transaction_status,
    ft.is_first_purchase,
    ft.cost_of_goods,
    ft.gross_profit,
    ft.profit_margin,
    ft.year_month,
    ft.customer_age_days,
    ft.ltv_to_date
FROM fact_transactions ft
WHERE ft.transaction_status = 'completed';

-- -----------------------------------------------------------------------------
-- View: one aggregated row per customer for quick customer-level reporting
-- Joins to dim_customers to include dimension attributes
-- -----------------------------------------------------------------------------
CREATE VIEW IF NOT EXISTS vw_customer_summary AS
SELECT
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.country,
    c.customer_segment,
    c.age_group,
    c.channel_acquisition,
    COUNT(ft.transaction_id)          AS total_transactions,
    SUM(ft.net_revenue)               AS total_revenue,
    MIN(ft.transaction_date)          AS first_purchase_date,
    MAX(ft.transaction_date)          AS last_purchase_date,
    CASE
        WHEN COUNT(ft.transaction_id) = 0 THEN NULL
        ELSE ROUND(SUM(ft.net_revenue) * 1.0 / COUNT(ft.transaction_id), 2)
    END                               AS avg_order_value
FROM dim_customers c
LEFT JOIN fact_transactions ft
       ON ft.customer_id = c.customer_id
      AND ft.transaction_status = 'completed'
GROUP BY
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.country,
    c.customer_segment,
    c.age_group,
    c.channel_acquisition;

-- -----------------------------------------------------------------------------
-- View: monthly revenue roll-up used by multiple dashboards
-- new_customers = had their first purchase in that month
-- returning_customers = had prior completed purchases before this month
-- -----------------------------------------------------------------------------
CREATE VIEW IF NOT EXISTS vw_monthly_revenue AS
WITH first_purchases AS (
    SELECT
        customer_id,
        MIN(year_month) AS first_purchase_month
    FROM fact_transactions
    WHERE transaction_status = 'completed'
    GROUP BY customer_id
)
SELECT
    ft.year_month,
    SUM(ft.net_revenue)                                        AS total_revenue,
    COUNT(ft.transaction_id)                                   AS total_orders,
    COUNT(DISTINCT CASE
        WHEN fp.first_purchase_month = ft.year_month
        THEN ft.customer_id
    END)                                                       AS new_customers,
    COUNT(DISTINCT CASE
        WHEN fp.first_purchase_month < ft.year_month
        THEN ft.customer_id
    END)                                                       AS returning_customers
FROM fact_transactions ft
JOIN first_purchases fp ON fp.customer_id = ft.customer_id
WHERE ft.transaction_status = 'completed'
GROUP BY ft.year_month
ORDER BY ft.year_month;
