-- Fix the inputs first, then rebuild gold with the normal job. Every statement can run again safely.

-- 1. Double load: keep one row per order, from the latest run.
CREATE OR REPLACE TABLE silver_orders AS
SELECT * FROM silver_orders
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY run_id DESC) = 1;

-- 2. Join fan-out: close each customer version on the day the next one starts.
CREATE OR REPLACE TABLE dim_customer AS
SELECT customer_id, segment, valid_from,
       least(valid_to, lead(valid_from, 1, valid_to) OVER (PARTITION BY customer_id ORDER BY valid_from)) AS valid_to
FROM dim_customer;

-- 3. Rebuild gold: the same statement as gold.sql.
CREATE OR REPLACE TABLE gold_daily_revenue AS
SELECT o.order_date, c.segment, count(*) AS orders, sum(o.amount_cents)::BIGINT AS revenue_cents
FROM silver_orders o
JOIN dim_customer c
  ON c.customer_id = o.customer_id AND o.order_date >= c.valid_from AND o.order_date < c.valid_to
GROUP BY o.order_date, c.segment;
