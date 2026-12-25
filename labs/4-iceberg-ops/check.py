import tempfile
import warnings
from pathlib import Path

import pyarrow as pa
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.expressions import GreaterThanOrEqual

from common import load

warnings.filterwarnings("ignore", module="pyiceberg")
STARTER_FAILS = {
    "batches that arrived after the bad job are kept",
    "compaction leaves at most 2 data files",
    "the finance close can still be read",
}
SCHEMA = pa.schema([("batch", pa.int64()), ("order_id", pa.int64()), ("amount_cents", pa.int64())])
ROWS = 50


def batch(n):
    ids = [n * 1000 + i for i in range(ROWS)]
    return pa.table({"batch": [n] * ROWS, "order_id": ids, "amount_cents": [500 + (i * 37) % 9000 for i in ids]}, schema=SCHEMA)


def build(work: Path):
    """Create the table orders with 14 batches and one bad overwrite after batch 12."""
    (work / "lake").mkdir(parents=True, exist_ok=True)
    lake = (work / "lake").as_posix()
    catalog = SqlCatalog("lab", uri=f"sqlite:///{lake}/catalog.db", warehouse=lake)
    catalog.create_namespace("shop")
    table = catalog.create_table("shop.orders", schema=SCHEMA)
    for n in range(1, 13):
        table.append(batch(n))
        if n == 8:
            close = table.current_snapshot().snapshot_id
    # The bad job: a test run with the wrong filter replaced batches 5 to 12 with ten test rows.
    test_rows = pa.table({"batch": [0] * 10, "order_id": list(range(10)), "amount_cents": [1] * 10}, schema=SCHEMA)
    table.overwrite(test_rows, overwrite_filter=GreaterThanOrEqual("batch", 5))
    table.append(batch(13))
    table.append(batch(14))
    with table.transaction() as tx:
        tx.set_properties({"finance.close-snapshot-id": str(close)})
    return catalog, table, close


def setup(work: Path):
    catalog, _, _ = build(work)
    catalog.engine.dispose()


def rows(table, **scan):
    return sorted(map(tuple, (r.values() for r in table.scan(**scan).to_arrow().to_pylist())))


def check(work: Path, report):
    maintain = load(work / "maintain.py")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # the broken table in the work folder stays as it is
        check_table(maintain, Path(tmp).resolve(), report)


def check_table(maintain, folder: Path, report):
    catalog, table, close = build(folder)
    try:
        expected = {n: sorted(map(tuple, (r.values() for r in batch(n).to_pylist()))) for n in range(1, 15)}
        finance = [r for n in range(1, 9) for r in expected[n]]

        maintain.recover(table)
        table.refresh()
        found = rows(table)
        lost = [n for n in range(1, 13) if [r for r in found if r[0] == n] != expected[n]]
        report.ok("the overwritten batches are back and the test rows are gone", not lost and not [r for r in found if r[0] == 0],
                  f"wrong batches among 1 to 12: {lost or 'none'}, test rows: {sum(r[0] == 0 for r in found)}")
        lost = [n for n in (13, 14) if [r for r in found if r[0] == n] != expected[n]]
        report.ok("batches that arrived after the bad job are kept", not lost, f"missing or wrong: {lost or 'none'}")

        files = table.inspect.files().num_rows
        maintain.compact(table)
        table.refresh()
        now = table.inspect.files().num_rows
        report.ok("compaction leaves at most 2 data files", now <= 2, f"{files} files before, {now} after")
        report.ok("compaction does not change any row", rows(table) == found, f"{len(found)} rows before, {len(rows(table))} after")

        before = len(table.snapshots())
        maintain.expire(table)
        table.refresh()
        kept = len(table.snapshots())
        on_disk = len(list((folder / "lake").rglob("*.parquet")))
        report.ok("expiry keeps at most 3 snapshots", kept <= 3,
                  f"{before} snapshots before, {kept} after; {on_disk} Parquet files on disk, {table.inspect.files().num_rows} used by the current table")
        readable = table.snapshot_by_id(close) is not None and rows(table, snapshot_id=close) == finance
        report.ok("the finance close can still be read", readable, f"snapshot {close} (batches 1 to 8)" + ("" if readable else " is gone"))
        report.ok("expiry does not change the current rows", rows(table) == found, f"{len(rows(table))} rows")
    finally:
        catalog.engine.dispose()
