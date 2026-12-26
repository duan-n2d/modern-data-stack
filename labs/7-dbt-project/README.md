# Lab 7: every dbt test is green and the revenue is wrong

**Where you are:** the shop has moved its transformations to dbt. Every night a job loads new rows and runs `dbt build`. The build has been green for weeks. Finance says that the revenue is too high, and support finds orders that are not in the warehouse at all.

**Why it matters:** a green build proves only what the tests ask. An incremental model can lose rows without an error, a join can multiply money, and `unique` on the key of the result sees neither.

## Start

```sh
python labs/lab.py start 7-dbt-project
cd labs/work/7-dbt-project
dbt build
```

That is the state after the first night, and it is green. Now bring the next night:

```sh
python load.py 2        # raw tables after night 2; there are four nights
dbt build
dbt show --limit 10 --inline "select * from {{ ref('daily_revenue') }} order by order_date desc"
python ../../lab.py check 7
```

Do the same with nights 3 and 4, one at a time, and look for the damage: the revenue is wrong from the first night, and the first orders go missing on night 3. After you repair the filter, run `dbt build --full-refresh` once: not every repair brings back the orders that the old filter lost.

To start again from the first night: `python load.py 1`, then `dbt build --full-refresh`. The checks use their own copy of your project and load all four nights. They run dbt more than ten times, so they need about half a minute.

| Model | What it is |
|---|---|
| `stg_orders` | One row per *version* of an order: `updated_at` is when the shop changed it, `loaded_at` is when it reached you |
| `stg_payments` | One row per payment; an order can have none, one or several |
| `fct_orders` | One row per order, its latest version. Incremental |
| `daily_revenue` | One row per order day, without cancelled orders. Finance reads this table |

The first night loads the history. After that, the shop promises that a version arrives at most three days after the change. Versions of one order can arrive in the wrong order.

## Your task

1. Repair `fct_orders`. After every night it must hold the latest version of every order. Keep it incremental: a nightly run must not process orders again that have not changed for weeks. The job can miss a night, and the next run must catch up.
2. Repair `daily_revenue`. Orders, revenue and paid amount must all be right, also for orders that are not paid yet.
3. Finance reads exactly these columns: `order_date` date, `orders` bigint, `revenue_cents` bigint, `paid_cents` bigint. Make dbt refuse a build that would rename or retype one of them, *before* it replaces the table.
4. Write tests that would have caught both bugs. The checks put the old `fct_orders.sql` and the old `daily_revenue.sql` back, one at a time, and a test of yours has to fail.

Keep the schema, the names and the columns of the models. You need no dbt packages.

<details><summary>Hint 1: which rows does the filter skip?</summary>

Read the `where` in `fct_orders.sql` with this row in mind: changed on Monday, loaded on Wednesday, while the table already has changes from Tuesday.
</details>

<details><summary>Hint 2: I filter on loaded_at now, and one check fails</summary>

An old version can arrive after a newer one. If the run sees only the rows that arrived tonight, it takes the old version for the latest. Find the orders that changed, then look at all their versions. Or look back far enough on `updated_at`.
</details>

<details><summary>Hint 3: the revenue</summary>

Count the rows for one order that was paid in two parts, before and after the join. `distinct` hides the problem in one column and cannot repair the sum: two orders can have the same amount.
</details>

<details><summary>Hint 4: a test that would have caught it</summary>

Compare two tables that must agree: the fact with staging, and the report with the fact. A file in `tests/` with a query that returns the rows that disagree is a test.
</details>

## Done when

All ten checks pass. Then answer for your own project: which of its tests has ever failed for a good reason?

## In production

- **Reconcile on purpose.** An incremental model is a promise that it equals a full rebuild. Compare recent days in every run and all history once a week. A full refresh repairs the drift, but it also hides it.
- **Later than promised still happens.** Three days cover this shop. Count what arrives later, and alert on it instead of making the window longer and longer.
- **Data tests run after the table is built.** When one fails, dbt skips the models downstream, but the wrong table is already there. Contracts and unit tests are checked before. To hold back wrong *values*, build in a separate schema and swap after the tests (lab 3).
- **Renaming a public column** needs a new model version and a date for the end of the old one. A contract stops an accident, not a colleague who changes the YAML as well, so review that file.
- **`microbatch`** rebuilds whole periods of an event time and has a `lookback`. It fits events that never change. Here an order has one row and its change time moves, so batches by `updated_at` would keep the old row in the old batch.

Read more: [dbt: incremental models](https://docs.getdbt.com/docs/build/incremental-models), [dbt: data tests](https://docs.getdbt.com/docs/build/data-tests), [dbt: model contracts](https://docs.getdbt.com/docs/mesh/govern/model-contracts). The lab was last run with dbt Core 1.12 and dbt-duckdb 1.12.
