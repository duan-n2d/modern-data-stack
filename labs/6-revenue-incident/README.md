# Lab 6: the revenue report is too high

**Where you are:** it is the morning of 31 May. Finance says that the revenue report for May so far is higher than the ledger. The night shift already "fixed" the dashboard. You are on call.

**Why it matters:** real incidents often have more than one cause, and some odd-looking things in the logs are harmless. A repair that only changes the report comes undone at the next scheduled run.

## Start

```sh
python labs/lab.py start 6-revenue-incident
python labs/lab.py check 6-revenue-incident
```

Open `labs/work/6-revenue-incident/warehouse.duckdb` with the DuckDB CLI or Python. The checks work on their own copy, so you can experiment. Close your connection before you use `--reset`.

| Table | What it is |
|---|---|
| `bronze_orders` | Orders as they arrived. Finance has confirmed that they are complete and correct |
| `silver_orders` | Cleaned orders, with the `run_id` that wrote each row |
| `dim_customer` | Customer segment over time: a version is valid from `valid_from` up to, not including, `valid_to` |
| `gold_daily_revenue` | The report, built by `gold.sql` every night |
| `finance_ledger` | The correct revenue per day |
| `job_runs` | What ran, how it was started and how it wrote |

## Your task

1. Fill in `answers.json`: the days that were loaded twice, the first day the join multiplied rows, the number of customers affected by that, and by how much May is overstated in total, in cents.
2. Replace the quick fix in `repair.sql` with a repair of the *inputs*. End the file with the statement from `gold.sql`, so that the report is right at once. After that, `gold.sql` must give the right numbers on its own, tonight and every night.

<details><summary>Hint 1: where to begin</summary>

Compare gold with the ledger per day. How many days are wrong, and do they form one group or two? Then compare one layer at a time: bronze with silver, silver with gold.
</details>

<details><summary>Hint 2: silver is right but gold is not</summary>

Count the rows before and after the join. A join key that should match one row, but matches two, multiplies money.
</details>

<details><summary>Hint 3: things that look guilty</summary>

One day has three times the usual orders. One job run failed. Check both against the ledger before you repair anything.
</details>

## Done when

All eight checks pass. Then write the postmortem in ten lines: what happened, who was affected, both causes, how you know, and one prevention for each cause with an owner and a date.

## In production

- **Prevention is cheap here.** A uniqueness test on `silver_orders.order_id`, a no-overlap test on `dim_customer` and a daily comparison with the ledger would each have caught this on the first day.
- **Take away the append mode.** If a manual backfill can only replace a day, it cannot load it twice (lab 3).
- **Tell the readers first.** Mark the report as wrong, with a time for the next update, before you start to dig.
