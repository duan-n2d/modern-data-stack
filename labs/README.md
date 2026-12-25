# Hands-on labs

Eight labs follow one online shop from its database to its revenue report, and to the people who want its data. Each lab gives you code that looks right and is wrong in the way it is often wrong in production. You fix it, and a set of checks tells you whether the fix holds under replays, crashes, late data and bad input.

Everything runs on your computer with Python. There is no Docker, no cloud account and nothing to pay for. All data is synthetic and the same on every run.

```text
shop database
   |  change log: duplicates, late deliveries, deletes
   v
[1 cdc-apply]        silver orders = exact copy of the source
   |
   +--> [2 late-events]     live totals per minute, from out-of-order events
   |
   v
[3 safe-backfill]    gold revenue, one day at a time, checked before it is published
   |
   +--> [7 dbt-project]     the same table built with dbt: green tests, wrong revenue
   +--> [4 iceberg-ops]     table recovery, compaction and snapshot expiry
   +--> [5 scan-cost]       a file layout that reads 10 percent of the bytes or less
   v
revenue report --> [6 revenue-incident]   the report is wrong: find out why and repair it
   |
   v
other readers  --> [8 private-data]       share the data without the people in it, and erase a customer
```

## Set up

You need Python 3.12, 3.13 or 3.14. PyIceberg 0.12.0 has no ready-made package for 3.15 yet. From the repository root:

```sh
python3 -m venv .venv         # Windows: python -m venv .venv
. .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r labs/requirements.txt
python labs/lab.py list
```

## Work on a lab

```sh
python labs/lab.py start 1    # creates labs/work/1-cdc-apply with the data and the files to edit
python labs/lab.py check 1    # run it as often as you like
```

`labs/work/` is ignored by Git. `start` never overwrites existing work unless you add `--reset`. The reference solution is in the `solution/` folder of each lab. Try first: the failing checks tell you which case breaks.

## The labs

| Lab | You practise | Level | Time |
|---|---|---|---|
| [1-cdc-apply](1-cdc-apply/README.md) | Applying a change log with duplicates, late events and deletes | Foundation | 30 min |
| [2-late-events](2-late-events/README.md) | Event time, watermarks, late data, idle partitions | Practitioner | 45 min |
| [3-safe-backfill](3-safe-backfill/README.md) | Idempotent daily jobs, atomic publishing, quality gates | Foundation | 45 min |
| [4-iceberg-ops](4-iceberg-ops/README.md) | Snapshots, rollback, compaction, tags, expiry | Practitioner | 45 min |
| [5-scan-cost](5-scan-cost/README.md) | Partitioning, sorting, file count, bytes read | Practitioner | 30 min |
| [6-revenue-incident](6-revenue-incident/README.md) | Finding two root causes with SQL and repairing the inputs | Senior | 60 min |
| [7-dbt-project](7-dbt-project/README.md) | Incremental models, late rows, joins, contracts, tests that can fail | Foundation | 60 min |
| [8-private-data](8-private-data/README.md) | Pseudonyms, row filters, small groups, erasure and restored backups | Senior | 75 min |

Times are estimates for someone who knows the level's basics. The numbers are names, not an order: [Learning paths by level](https://duan-n2d.github.io/modern-data-stack/#/intro/levels) shows when to do which lab.

## What the labs do not cover

They run on one machine, so they teach correctness and recovery, not cluster operations. Broker failover, shuffle tuning, autoscaling and warehouse roles need the real systems. Each lab ends with notes on how the same problem appears in Kafka, Flink, Spark, Iceberg, Airflow or dbt.

## For contributors

`python labs/lab.py test` runs in CI. It proves that every starter fails exactly the checks listed in `STARTER_FAILS` and that every solution passes all of them. A lab whose starter passes teaches nothing, so that counts as a failure.
