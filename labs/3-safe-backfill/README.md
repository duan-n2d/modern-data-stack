# Lab 3: publish a day safely, again and again

**Where you are:** a scheduler calls your job once per day. The job reads `bronze_orders` and publishes that day in `gold_daily_revenue`, which feeds the revenue report.

**Why it matters:** every scheduler retries, and every team backfills. A job that is only right the first time doubles revenue on the second run. A job without a gate publishes whatever the source sends.

## Start

```sh
python labs/lab.py start 3-safe-backfill
python labs/lab.py check 3-safe-backfill
```

Edit `labs/work/3-safe-backfill/job.py`. `con` is a DuckDB connection. Use only `con.execute(sql, params)`: the checks count its statements to crash your job.

| Table | Columns |
|---|---|
| `bronze_orders` | `order_id`, `order_date`, `amount_cents` |
| `gold_daily_revenue` | `order_date`, `orders`, `revenue_cents` |
| `job_runs` | `order_date`, `status` (`published` or `blocked`), `reason` |

## Your task

1. Running a day twice must change nothing. Running it after late orders arrive must include them.
2. If the worker dies before any statement, readers must see the old day or the new day, never something in between. The checks crash your job before every single statement to test this.
3. A day that breaks the contract must not be published. Keep the last good version, write a `blocked` row with a reason, and return normally so that the next days still run.

The contract: at least one order, no null or negative amounts, no duplicate order ids, and not less than half the usual number of orders. One day in the data is quiet but correct, so a gate that is too strict fails as well.

<details><summary>Hint 1: retries and crashes</summary>

Replace the whole day instead of adding to it. Which statements have to succeed or fail together?
</details>

<details><summary>Hint 2: what is "usual"?</summary>

A median over the days before is not disturbed by one bad day. Take it from bronze: gold can have gaps during a backfill.
</details>

## Done when

All eight checks pass. Write down who should be told when a day is blocked, and how quickly.

## In production

- **The pattern has a name: write, audit, publish.** On Iceberg you can write to a branch, test it and then move `main`. In a warehouse you can build next to the live table and swap.
- **Airflow and Dagster** pass the day to your code. Never use the current date inside the job, or a backfill will load today again and again.
- **dbt:** on BigQuery and Spark, `insert_overwrite` with `partition_by` replaces whole partitions. On Snowflake it replaces the **whole table**; use `microbatch` or `delete+insert` there. `append` replaces nothing and has the same bug as the starter.
- **Blocking is not free.** The report is now stale instead of wrong. Say so on the report.

Read more: [Airflow: backfill](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/backfill.html), [dbt: incremental strategy](https://docs.getdbt.com/docs/build/incremental-strategy)
