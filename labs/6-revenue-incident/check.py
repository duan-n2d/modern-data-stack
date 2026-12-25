import datetime as dt
import json
import random
import shutil
import tempfile
from pathlib import Path

import duckdb

from common import fill

STARTER_FAILS = {
    "double_loaded_days", "fan_out_first_day", "fan_out_customers", "overstated_cents",
    "revenue by segment is right after the repair",
    "the next scheduled run is right too",
}
GOLD = (Path(__file__).parent / "gold.sql").read_text(encoding="utf-8")
DAYS = [dt.date(2026, 5, 1) + dt.timedelta(days=i) for i in range(30)]
TWICE, FAN_OUT_FROM, CAMPAIGN, RETRY = DAYS[6:8], DAYS[17], DAYS[21], DAYS[11]
FOREVER = dt.date(9999, 12, 31)


def data(seed=11):
    """Return clean silver rows, clean dimension rows and the customers whose old version was not closed."""
    rng = random.Random(seed)
    moved = sorted(rng.sample(range(1, 201), 15))
    dim = []
    for customer in range(1, 201):
        segment = rng.choice(["consumer", "business"])
        if customer in moved:
            dim += [(customer, segment, DAYS[0], FAN_OUT_FROM), (customer, "partner", FAN_OUT_FROM, FOREVER)]
        else:
            dim.append((customer, segment, DAYS[0], FOREVER))
    silver, order_id = [], 0
    for number, day in enumerate(DAYS, 1):
        for _ in range(130 if day == CAMPAIGN else rng.randint(38, 46)):
            order_id += 1
            silver.append((order_id, rng.randint(1, 200), day, rng.randint(500, 20000), number))
    return silver, dim, moved


def build(con, broken):
    silver, dim, moved = data()
    bronze = [r[:4] for r in silver]
    runs = [(n, "load_silver", d, "schedule", "replace day", "success") for n, d in enumerate(DAYS, 1)]
    if broken:
        silver = silver + [(*r[:4], 100 + TWICE.index(r[2])) for r in silver if r[2] in TWICE]
        dim = [(c, s, a, FOREVER) if c in moved and a == DAYS[0] else (c, s, a, b) for c, s, a, b in dim]
    runs += [(100 + i, "load_silver", d, "manual backfill", "append", "success") for i, d in enumerate(TWICE)]
    runs += [(110, "load_silver", RETRY, "retry", "replace day", "failed"), (111, "load_dim_customer", FAN_OUT_FROM, "manual load", "insert only", "success")]
    con.execute("CREATE TABLE bronze_orders (order_id BIGINT, customer_id BIGINT, order_date DATE, amount_cents BIGINT)")
    con.execute("CREATE TABLE silver_orders (order_id BIGINT, customer_id BIGINT, order_date DATE, amount_cents BIGINT, run_id BIGINT)")
    con.execute("CREATE TABLE dim_customer (customer_id BIGINT, segment VARCHAR, valid_from DATE, valid_to DATE)")
    con.execute("CREATE TABLE job_runs (run_id BIGINT, job VARCHAR, order_date DATE, trigger VARCHAR, write_mode VARCHAR, status VARCHAR)")
    con.execute("CREATE TABLE finance_ledger (order_date DATE, revenue_cents BIGINT)")
    for table, rows in (("bronze_orders", bronze), ("silver_orders", silver), ("dim_customer", dim), ("job_runs", runs)):
        fill(con, table, rows)
    con.execute("INSERT INTO finance_ledger SELECT order_date, sum(amount_cents) FROM bronze_orders GROUP BY order_date")
    con.execute(GOLD)


def gold(con):
    return con.execute("SELECT order_date, segment, orders::BIGINT, revenue_cents::BIGINT FROM gold_daily_revenue ORDER BY ALL").fetchall()


def setup(work: Path):
    (work / "warehouse.duckdb").unlink(missing_ok=True)
    with duckdb.connect(str(work / "warehouse.duckdb")) as con:
        build(con, broken=True)
    shutil.copy(Path(__file__).parent / "gold.sql", work / "gold.sql")


def check(work: Path, report):
    with duckdb.connect() as con:
        build(con, broken=False)
        right = gold(con)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # never touch the learner's evidence
        with duckdb.connect(str(Path(tmp) / "warehouse.duckdb")) as con:
            build(con, broken=True)
            overstated = con.execute("SELECT (SELECT sum(revenue_cents) FROM gold_daily_revenue) - (SELECT sum(revenue_cents) FROM finance_ledger)").fetchone()[0]
            answers = json.loads((work / "answers.json").read_text(encoding="utf-8"))
            truth = {"double_loaded_days": [str(d) for d in TWICE], "fan_out_first_day": str(FAN_OUT_FROM), "fan_out_customers": len(data()[2]), "overstated_cents": overstated}
            for key, value in truth.items():
                given = answers.get(key)
                given = sorted(given) if isinstance(given, list) else given
                report.ok(key, given == value, f"your answer: {given}")

            repair = (work / "repair.sql").read_text(encoding="utf-8")
            con.execute(repair)
            off = con.execute("""SELECT count(*) FROM (SELECT order_date, sum(revenue_cents) AS cents FROM gold_daily_revenue GROUP BY ALL) g
                                 FULL JOIN finance_ledger f USING (order_date) WHERE g.cents IS DISTINCT FROM f.revenue_cents""").fetchone()[0]
            report.ok("gold equals the finance ledger after the repair", off == 0, f"{off} of {len(DAYS)} days differ")
            report.ok("revenue by segment is right after the repair", gold(con) == right, f"{len(set(gold(con)) ^ set(right))} rows differ")
            con.execute(GOLD)
            report.ok("the next scheduled run is right too", gold(con) == right, f"{len(set(gold(con)) ^ set(right))} rows differ after gold.sql runs again")
            con.execute(repair)
            report.ok("the repair can run twice", con.execute("SELECT sum(revenue_cents) FROM gold_daily_revenue").fetchone() == con.execute("SELECT sum(revenue_cents) FROM finance_ledger").fetchone(), "total compared with the ledger after a second run")
