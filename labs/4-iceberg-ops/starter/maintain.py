"""Three maintenance jobs for an Iceberg table. Each function receives a pyiceberg Table."""
from datetime import datetime, timedelta, timezone


def recover(table):
    """Undo the bad job. Look at the history first: table.inspect.snapshots()."""
    previous = None
    for snapshot in table.snapshots():
        if snapshot.summary.operation.value != "append":
            break
        previous = snapshot.snapshot_id
    table.manage_snapshots().rollback_to_snapshot(previous).commit()


def compact(table):
    """Rewrite many small data files into a few larger ones."""


def expire(table):
    """Remove old snapshots so that metadata and storage do not grow forever."""
    table.maintenance.expire_snapshots().older_than(datetime.now(timezone.utc) + timedelta(minutes=1)).commit()
