-- A delete is a state, not an absence: keep the row with its LSN so an older event can never bring it back.
CREATE TABLE IF NOT EXISTS silver_orders (
    order_id     BIGINT PRIMARY KEY,
    customer_id  BIGINT,
    status       VARCHAR,
    amount_cents BIGINT,
    lsn          BIGINT,
    is_deleted   BOOLEAN
);

CREATE OR REPLACE VIEW orders_current AS
SELECT order_id, customer_id, status, amount_cents
FROM silver_orders
WHERE NOT is_deleted;

MERGE INTO silver_orders AS t
USING (
    -- One change per key: MERGE is only defined when each target row matches at most one source row.
    SELECT * FROM batch_changes
    QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY lsn DESC) = 1
) AS s ON t.order_id = s.order_id
-- The same rule for every operation, deletes included: the newer LSN wins.
WHEN MATCHED AND s.lsn > t.lsn THEN UPDATE SET
    customer_id = s.customer_id, status = s.status, amount_cents = s.amount_cents, lsn = s.lsn, is_deleted = (s.op = 'd')
-- Store deletes for unknown keys too: the create event may still be on its way.
WHEN NOT MATCHED THEN INSERT
    VALUES (s.order_id, s.customer_id, s.status, s.amount_cents, s.lsn, s.op = 'd');
