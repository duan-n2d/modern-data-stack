-- Write the table events(event_id, event_date, customer_id, country, amount_cents) as Parquet under {lake}.
COPY events TO '{lake}/events.parquet' (FORMAT parquet, ROW_GROUP_SIZE 20480);
