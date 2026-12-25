"""Three maintenance jobs for an Iceberg table. Each function receives a pyiceberg Table."""
from datetime import datetime, timedelta, timezone

from pyiceberg.expressions import GreaterThan


def recover(table):
    """Undo the bad job and keep the batches that were written after it."""
    snapshots = table.snapshots()
    first_bad = next(i for i, s in enumerate(snapshots) if s.summary.operation.value != "append")
    good = snapshots[first_bad - 1].snapshot_id
    last_good_batch = max(table.scan(snapshot_id=good, selected_fields=("batch",)).to_arrow()["batch"].to_pylist())
    # A rollback drops every later commit, not only the bad one, so save the good rows written since.
    later = table.scan(row_filter=GreaterThan("batch", last_good_batch)).to_arrow()
    table.manage_snapshots().rollback_to_snapshot(good).commit()
    table.refresh()
    table.append(later)


def compact(table):
    """Rewrite many small data files into a few larger ones."""
    # Fine for a table that fits in memory. At scale use an engine procedure such as Spark's rewrite_data_files.
    table.overwrite(table.scan().to_arrow())


def expire(table):
    """Remove old snapshots, but keep the one the finance close was made from."""
    close = int(table.properties["finance.close-snapshot-id"])
    # Expiry never removes a snapshot that a branch or tag points to.
    table.manage_snapshots().create_tag(snapshot_id=close, tag_name="finance-close").commit()
    table.refresh()
    table.maintenance.expire_snapshots().older_than(datetime.now(timezone.utc) + timedelta(minutes=1)).commit()
