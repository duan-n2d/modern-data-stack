-- Partition by the column every query filters on, then sort inside each file by the next most selective one,
-- so that min/max statistics become narrow. Small row groups fit this small dataset; keep the default at scale.
COPY (SELECT * FROM events ORDER BY event_date, customer_id)
TO '{lake}' (FORMAT parquet, PARTITION_BY (event_date), ROW_GROUP_SIZE 2048, OVERWRITE_OR_IGNORE);
