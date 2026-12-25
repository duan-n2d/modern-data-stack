import datetime as dt
import random
from pathlib import Path

import duckdb

from common import fill, load

STARTER_FAILS = {
    "running a day twice changes nothing",
    "a backfill picks up late orders",
    "a crash never leaves a partial or doubled day",
    "a retry after a crash gives the right numbers",
    "a bad day is blocked and the last good version stays",
    "job_runs records why a day was blocked",
}
START = dt.date(2026, 3, 1)
DAYS = [START + dt.timedelta(days=i) for i in range(17)]
QUIET = DAYS[9]
BROKEN = {
    DAYS[11]: "a quarter of the amounts are null",
    DAYS[12]: "12 orders instead of about 100",
    DAYS[13]: "one negative amount",
    DAYS[14]: "one order id twice",
    DAYS[15]: "no orders",
}


def bronze(seed=5):
    rng = random.Random(seed)
    rows, order_id = [], 0
    for day in DAYS:
        count = {QUIET: 60, DAYS[12]: 12, DAYS[15]: 0}.get(day, rng.randint(95, 105))  # 60 is a quiet but real day
        for i in range(count):
            order_id += 1
            rows.append((order_id, day, None if day == DAYS[11] and i % 4 == 0 else rng.randint(500, 9000)))
        if day == DAYS[13]:
            rows[-1] = (order_id, day, -500)
        if day == DAYS[14]:
            rows.append(rows[-1])
    return rows


def reset(con):
    """Put the warehouse back to its first state."""
    con.execute("CREATE OR REPLACE TABLE bronze_orders AS FROM source")
    con.execute("CREATE OR REPLACE TABLE gold_daily_revenue (order_date DATE, orders BIGINT, revenue_cents BIGINT)")
    con.execute("CREATE OR REPLACE TABLE job_runs (order_date DATE, status VARCHAR, reason VARCHAR)")


class Crash(Exception):
    pass


class Connection:
    """One worker with its own connection. Dies before statement number `crash_at`, like a killed worker."""

    def __init__(self, con, crash_at=None):
        self.con, self.crash_at, self.count = con.cursor(), crash_at, 0

    def execute(self, sql, params=None):
        result, statements = self.con, duckdb.extract_statements(sql)
        for i, statement in enumerate(statements, 1):  # one string can hold several statements, and each one commits on its own
            if self.count == self.crash_at:
                raise Crash
            self.count += 1
            result = self.con.execute(statement, params) if params is not None and i == len(statements) else self.con.execute(statement)
        return result


def truth(con, day):
    return con.execute("SELECT count(*), sum(amount_cents) FROM bronze_orders WHERE order_date = ?", [day]).fetchone()


def gold(con, day):
    return con.execute("SELECT orders, revenue_cents FROM gold_daily_revenue WHERE order_date = ?", [day]).fetchall()


def check(work: Path, report):
    job = load(work / "job.py")
    healthy = [d for d in DAYS if d not in BROKEN]

    con = duckdb.connect()
    con.execute("SET threads = 1")
    con.execute("CREATE TABLE source (order_id BIGINT, order_date DATE, amount_cents BIGINT)")
    fill(con, "source", bronze())
    reset(con)
    for day in DAYS[:11]:
        job.run(Connection(con), day)
    wrong = [str(d) for d in DAYS[:11] if gold(con, d) != [truth(con, d)]]
    report.ok("a first run publishes every healthy day", not wrong, f"days that differ from bronze: {wrong or 'none'} (the quiet day {QUIET} is healthy)")

    before = [gold(con, d) for d in DAYS[:11]]
    for day in DAYS[:11]:
        job.run(Connection(con), day)
    changed = sum(b != gold(con, d) for b, d in zip(before, DAYS))
    report.ok("running a day twice changes nothing", changed == 0, f"{changed} of 11 days changed on the second run")

    reset(con)
    for day in DAYS[:6]:
        job.run(Connection(con), day)
    con.execute("INSERT INTO bronze_orders SELECT 90000 + i, DATE '2026-03-03', 1000 FROM range(5) r(i)")
    for day in DAYS[1:4]:
        job.run(Connection(con), day)
    report.ok("a backfill picks up late orders", all(gold(con, d) == [truth(con, d)] for d in DAYS[:6]),
              f"2026-03-03 has {gold(con, DAYS[2])}, bronze says {truth(con, DAYS[2])}")

    reset(con)
    for day in DAYS[:3]:
        job.run(Connection(con), day)
    day, old = DAYS[2], gold(con, DAYS[2])
    con.execute("INSERT INTO bronze_orders VALUES (99999, ?, 700)", [day])
    probe = Connection(con)
    job.run(probe, day)
    damaged, unhealed = [], []
    for step in range(probe.count + 1):
        reset(con)
        for d in DAYS[:3]:
            job.run(Connection(con), d)
        con.execute("INSERT INTO bronze_orders VALUES (99999, ?, 700)", [day])
        worker = Connection(con, crash_at=step)
        try:
            job.run(worker, day)
        except Crash:
            pass
        worker.con.close()  # the database drops an open transaction and temporary tables
        if gold(con, day) not in (old, [truth(con, day)]):
            damaged.append(step)
        job.run(Connection(con), day)
        if gold(con, day) != [truth(con, day)]:
            unhealed.append(step)
    report.ok("a crash never leaves a partial or doubled day", not damaged, f"crashed before each of {probe.count} statements; consumers saw a wrong day after a crash at: {damaged or 'none'}")
    report.ok("a retry after a crash gives the right numbers", not unhealed, f"still wrong after the retry when the crash was at: {unhealed or 'none'}")

    reset(con)
    fill(con, "gold_daily_revenue", [(d, 100, 500000) for d in BROKEN])  # yesterday's correct version
    for d in DAYS:
        job.run(Connection(con), d)
    lost = [f"{d} ({why})" for d, why in BROKEN.items() if gold(con, d) != [(100, 500000)]]
    report.ok("a bad day is blocked and the last good version stays", not lost, f"days that lost their good version: {', '.join(lost) or 'none'}")
    report.ok("a bad day does not stop the days after it", all(gold(con, d) == [truth(con, d)] for d in healthy), f"{sum(gold(con, d) == [truth(con, d)] for d in healthy)} of {len(healthy)} healthy days are right")
    reasons = con.execute("SELECT order_date, reason FROM job_runs WHERE status = 'blocked' AND length(reason) > 0").fetchall()
    report.ok("job_runs records why a day was blocked", {r[0] for r in reasons} == set(BROKEN), f"blocked rows with a reason: {[(str(d), r) for d, r in reasons] or 'none'}")
