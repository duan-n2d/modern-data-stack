-- The scheduled job that builds gold_daily_revenue. It is correct: the inputs are not.
CREATE OR REPLACE TABLE gold_daily_revenue AS
SELECT o.order_date, c.segment, count(*) AS orders, sum(o.amount_cents)::BIGINT AS revenue_cents
FROM silver_orders o
JOIN dim_customer c
  ON c.customer_id = o.customer_id AND o.order_date >= c.valid_from AND o.order_date < c.valid_to
GROUP BY o.order_date, c.segment;
