# Lab 4: recover and maintain an Iceberg table

**Where you are:** orders are stored in an Apache Iceberg table, written in small batches. A test job with a wrong filter has just overwritten batches 5 to 12 with ten test rows. Two good batches, 13 and 14, arrived after that.

**Why it matters:** snapshots make recovery possible, but the obvious recovery loses data, and the usual cleanup can delete the state your auditors need.

## Start

```sh
python labs/lab.py start 4-iceberg-ops
python labs/lab.py check 4-iceberg-ops
```

Edit `labs/work/4-iceberg-ops/maintain.py`. The lab uses PyIceberg with a SQLite catalog and local files, so there is no server to run. To look at the broken table, run this in the work folder:

```python
from pathlib import Path
from pyiceberg.catalog.sql import SqlCatalog

lake = Path("lake").resolve().as_posix()
table = SqlCatalog("lab", uri=f"sqlite:///{lake}/catalog.db", warehouse=lake).load_table("shop.orders")
for s in table.inspect.snapshots().select(["committed_at", "snapshot_id", "operation"]).to_pylist():
    print(s)
print(table.inspect.files().num_rows, "data files", table.properties)
```

Every check starts from a new copy of the broken table. The one in your work folder stays broken, so you can look at it at any time.

## Your task

1. `recover`: bring batches 5 to 12 back, remove the test rows, keep batches 13 and 14.
2. `compact`: leave at most two data files, without changing a row.
3. `expire`: keep at most three snapshots. Finance made the month-end close from the snapshot stored in the table property `finance.close-snapshot-id`, and must still be able to read it.

<details><summary>Hint 1: batches 13 and 14 disappear</summary>

A rollback points the table at an older snapshot. Everything committed later is no longer part of the table, good or bad. What do you need to save first?
</details>

<details><summary>Hint 2: finance loses its snapshot</summary>

Expiry keeps every snapshot that a branch or a tag points to.
</details>

## Done when

All seven checks pass. Look at the evidence of the expiry check: far more Parquet files are on disk than the table uses. In PyIceberg 0.12.0 expiry changes the metadata only. Which job would remove those files, and why is it dangerous to run it while other writers are active?

## In production

- **Use engine procedures at scale.** With Spark: `rewrite_data_files`, `expire_snapshots` (which also deletes files that no remaining snapshot needs) and `remove_orphan_files` with a safe age limit.
- **Order matters:** compact, expire, then remove orphans. Compaction adds files; only expiry lets storage shrink.
- **Tag what you must keep** at the moment you use it, not when the cleanup job is written.
- **Deleting personal data is not finished with a delete statement.** Old snapshots still contain the rows until they expire and their files are gone.

Read more: [Iceberg maintenance](https://iceberg.apache.org/docs/latest/maintenance/), [Iceberg Spark procedures](https://iceberg.apache.org/docs/latest/spark-procedures/), [PyIceberg API](https://py.iceberg.apache.org/api/)
