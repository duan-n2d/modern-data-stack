import random
from pathlib import Path

import duckdb

from common import fill, sql_path

STARTER_FAILS = {
    "one row per order",
    "matches the source after all batches",
    "deleted orders stay deleted",
    "replaying the whole log changes nothing",
    "batches in reverse order give the same state",
}
COLUMNS = "order_id, customer_id, status, amount_cents"


def change_log(seed=7, orders=400):
    """Return (source rows, batches). Batches carry duplicates and late deliveries, as at-least-once CDC does."""
    rng = random.Random(seed)
    source, events, lsn = {}, [], 0

    def emit(op, order_id, row):
        nonlocal lsn
        lsn += rng.randint(1, 5)
        events.append((lsn, op, order_id, *row))

    for order_id in range(1, orders + 1):
        source[order_id] = [rng.randint(1, 60), "placed", rng.randint(500, 90000)]
        emit("c", order_id, source[order_id])
        for _ in range(rng.randint(0, 3)):
            target = rng.randint(1, order_id)
            if target in source:
                source[target][1] = rng.choice(["paid", "shipped", "returned"])
                source[target][2] += rng.randint(-300, 300)
                emit("u", target, source[target])
        if order_id % 11 == 0:
            target = rng.choice(sorted(source))
            emit("d", target, source.pop(target))
        if order_id % 80 == 0:  # the key is reused after a delete
            gone = next(e[2] for e in reversed(events) if e[1] == "d" and e[2] not in source)
            source[gone] = [rng.randint(1, 60), "placed", rng.randint(500, 90000)]
            emit("c", gone, source[gone])

    size = 150
    batches = [events[i:i + size] for i in range(0, len(events), size)]
    for i in range(1, len(batches)):  # redelivery: some events arrive again one or more batches later
        batches[i] = batches[i] + rng.sample([e for b in batches[:i] for e in b[:size]], 25)
        rng.shuffle(batches[i])
    rows = {(k, *v) for k, v in source.items()}
    return rows, batches


def apply(con, sql, batches):
    con.execute("CREATE TABLE IF NOT EXISTS batch_changes (lsn BIGINT, op VARCHAR, order_id BIGINT, customer_id BIGINT, status VARCHAR, amount_cents BIGINT)")
    for batch in batches:
        con.execute("DELETE FROM batch_changes")
        fill(con, "batch_changes", batch)
        con.execute(sql)
    return con.execute(f"SELECT {COLUMNS} FROM orders_current").fetchall()


def setup(work: Path):
    """Write the batches as a file so the learner can query them."""
    _, batches = change_log()
    con = duckdb.connect()
    con.execute("CREATE TABLE changes (batch INT, lsn BIGINT, op VARCHAR, order_id BIGINT, customer_id BIGINT, status VARCHAR, amount_cents BIGINT)")
    fill(con, "changes", [(i, *e) for i, b in enumerate(batches) for e in b])
    con.execute(f"COPY changes TO '{sql_path(work / 'changes.parquet')}' (FORMAT parquet)")


def check(work: Path, report):
    sql = (work / "apply.sql").read_text(encoding="utf-8")
    source, batches = change_log()

    con = duckdb.connect()
    rows = apply(con, sql, batches)
    keys = [r[0] for r in rows]
    source_keys = {r[0] for r in source}
    report.ok("one row per order", len(keys) == len(set(keys)), f"{len(keys)} rows for {len(set(keys))} orders")
    report.ok("matches the source after all batches", sorted(rows) == sorted(source),
              f"{len(source - set(rows))} source rows missing or stale, {len(set(rows) - source)} wrong rows")
    ghosts = sorted(set(keys) - source_keys)
    report.ok("deleted orders stay deleted", not ghosts, f"{len(ghosts)} deleted orders came back" + (f", for example order {ghosts[0]}" if ghosts else ""))

    again = apply(con, sql, batches)
    report.ok("replaying the whole log changes nothing", sorted(again) == sorted(rows), f"{len(rows)} rows before, {len(again)} after")

    backwards = apply(duckdb.connect(), sql, batches[::-1])
    report.ok("batches in reverse order give the same state", sorted(backwards) == sorted(source),
              f"{len(set(backwards) ^ source)} rows differ from the source")
