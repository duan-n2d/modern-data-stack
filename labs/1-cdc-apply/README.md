# Lab 1: apply a change log correctly

**Where you are:** the shop database sends every change as an event. You keep `silver_orders` equal to the source.

**Why it matters:** log-based CDC tools deliver *at least once*. After a restart some events arrive again, and a replay or a repartitioned topic can deliver an old event after a newer one. A merge that is right on a clean stream slowly drifts from the source.

## Start

```sh
python labs/lab.py start 1-cdc-apply
python labs/lab.py check 1-cdc-apply
```

Edit `labs/work/1-cdc-apply/apply.sql`. It runs once per batch in DuckDB. `changes.parquet` in the same folder holds all batches, so you can look at the events:

```sql
SELECT order_id, count(*), count(DISTINCT lsn) FROM 'changes.parquet' GROUP BY ALL ORDER BY 2 DESC LIMIT 5;
```

`lsn` is the position in the source log. For one order, a higher `lsn` is always the newer change. An order id can be used again after a delete.

## Your task

Make `orders_current` equal to the source after every batch has been applied, in any order, any number of times.

<details><summary>Hint 1: more than one row per order</summary>

One batch can hold several changes for the same order. What does `MERGE` do when two source rows match the same target row, or when neither matches yet?
</details>

<details><summary>Hint 2: deleted orders come back</summary>

After you delete the row, what is left to tell you that an older event is old?
</details>

<details><summary>Hint 3: reverse order still fails</summary>

A delete can arrive before the create event it belongs to. What should you store then?
</details>

## Done when

All five checks pass. Explain to a colleague why comparing `updated_at` instead of `lsn` would not be good enough.

## In production

- **Keep deletes as rows** (a tombstone or soft delete) for at least as long as an old event can be replayed. Clean them up later with a scheduled job.
- **Debezium** puts the log position in `source.lsn` for PostgreSQL. Flattening the event with the new record state transform drops deletes or marks them, depending on `delete.tombstone.handling.mode`; check that setting before you trust the target.
- **Spark and Iceberg:** a `MERGE` whose source has two rows for one target row fails with an error instead of picking one. That is safer, but you still have to choose the newest change first.
- **Reconcile on a schedule.** Compare counts and sums with the source per day. No merge logic replaces that check.

Read more: [Debezium PostgreSQL connector](https://debezium.io/documentation/reference/stable/connectors/postgresql.html), [DuckDB MERGE INTO](https://duckdb.org/docs/stable/sql/statements/merge_into)
