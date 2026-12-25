-- Runs once per batch. The runner fills batch_changes(lsn, op, order_id, customer_id, status, amount_cents)
-- first; op is 'c' (create), 'u' (update) or 'd' (delete). Consumers read only orders_current.
-- You may change the table, the view and the merge.

CREATE TABLE IF NOT EXISTS silver_orders (
    order_id     BIGINT,
    customer_id  BIGINT,
    status       VARCHAR,
    amount_cents BIGINT,
    lsn          BIGINT
);

CREATE OR REPLACE VIEW orders_current AS
SELECT order_id, customer_id, status, amount_cents
FROM silver_orders;

MERGE INTO silver_orders AS t
USING batch_changes AS s ON t.order_id = s.order_id
WHEN MATCHED AND s.op = 'd' THEN DELETE
WHEN MATCHED AND s.lsn > t.lsn THEN UPDATE SET
    customer_id = s.customer_id, status = s.status, amount_cents = s.amount_cents, lsn = s.lsn
WHEN NOT MATCHED AND s.op <> 'd' THEN INSERT
    VALUES (s.order_id, s.customer_id, s.status, s.amount_cents, s.lsn);
