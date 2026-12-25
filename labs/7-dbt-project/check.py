import datetime as dt
import random
import shutil
import tempfile
from pathlib import Path

import duckdb

from common import fill, sql_path

STARTER_FAILS = {
    "orders and changes that arrive late are not lost",
    "daily_revenue matches the orders and the payments",
    "a renamed or retyped column never reaches Finance",
    "your tests catch the old filter when it comes back",
    "your tests catch the old join when it comes back",
}
LAB = Path(__file__).parent
FIRST = dt.datetime(2026, 6, 1, 2)  # the first night; one load every night at 02:00
HISTORY = 30
OUT_OF_ORDER, UNTOUCHED = 1101, 400  # two orders with a special role, see data()
COLUMNS = ["order_date DATE", "orders BIGINT", "revenue_cents BIGINT", "paid_cents BIGINT"]


def data(seed=23):
    """Return rows for landing.orders and landing.payments. `night` says with which load a row arrives."""
    rng = random.Random(seed)
    orders, payments, order_id = [], [], 0

    def version(order, ordered_at, status, cents, updated_at, night=None):
        on_time = max(1, (updated_at - FIRST).days + 2)
        night = night or on_time
        orders.append((order, order % 211, status, cents, ordered_at, updated_at, FIRST + dt.timedelta(days=night - 1), night))

    for day in range(-HISTORY, 3):  # the last day ends two hours before night 4
        midnight = FIRST.replace(hour=0) + dt.timedelta(days=day)
        for i in range(40):
            order_id += 1
            ordered_at = midnight + dt.timedelta(minutes=3 + i * 35)
            cents = rng.randrange(1000, 9000, 500)  # few distinct prices: sum(DISTINCT ...) is wrong
            late = 3 if day == 0 and i % 9 == 4 else 4 if day == 0 and i % 9 == 7 else None  # sent by an app that was offline
            version(order_id, ordered_at, "placed", cents, ordered_at, late)
            night = orders[-1][-1]
            share = cents // 2 if order_id % 5 == 0 else cents  # every fifth order is paid in two equal parts
            for _ in range(0 if order_id % 17 == 0 or day == -HISTORY else cents // share):  # some orders are not paid, and one day has no payment at all
                payments.append((len(payments) + 1, order_id, share, night))
            if order_id in (OUT_OF_ORDER, UNTOUCHED) or late:
                continue
            changed_at = ordered_at + dt.timedelta(hours=rng.randint(1, 20))
            if rng.random() < 0.3 and changed_at < FIRST + dt.timedelta(days=3):
                night = max(1, (changed_at - FIRST).days + 2)
                delayed = night + 1 if 2 <= night <= 3 and order_id % 3 == 0 else None
                version(order_id, ordered_at, rng.choice(["shipped", "shipped", "cancelled"]), cents + rng.choice([0, 0, 500]), changed_at, delayed)

    placed = {r[0]: r[4] for r in orders}
    # Two changes on one day arrive in the wrong order: the one of 12:00 with night 2, the one of 08:00 with night 3.
    version(OUT_OF_ORDER, placed[OUT_OF_ORDER], "placed", 7000, FIRST + dt.timedelta(hours=10), night=2)
    version(OUT_OF_ORDER, placed[OUT_OF_ORDER], "placed", 9900, FIRST + dt.timedelta(hours=6), night=3)
    # An order from three weeks ago changes and arrives on time.
    version(UNTOUCHED + 1, placed[UNTOUCHED + 1], "cancelled", 7000, FIRST + dt.timedelta(days=1, hours=8))
    return orders, payments


def land(db):
    """Create landing tables with all four nights and raw tables with the first one."""
    orders, payments = data()
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE SCHEMA landing; CREATE SCHEMA raw")
        con.execute("""CREATE TABLE landing.orders (order_id BIGINT, customer_id BIGINT, status VARCHAR, amount_cents BIGINT,
                       ordered_at TIMESTAMP, updated_at TIMESTAMP, loaded_at TIMESTAMP, night INTEGER)""")
        con.execute("CREATE TABLE landing.payments (payment_id BIGINT, order_id BIGINT, paid_cents BIGINT, night INTEGER)")
        fill(con, "landing.orders", orders)
        fill(con, "landing.payments", payments)
    load(db, 1)


def load(db, night):
    with duckdb.connect(str(db)) as con:
        for table in ("orders", "payments"):
            con.execute(f"CREATE OR REPLACE TABLE raw.{table} AS SELECT * EXCLUDE (night) FROM landing.{table} WHERE night <= {night}")


def setup(work: Path):
    (work / "shop.duckdb").unlink(missing_ok=True)
    land(work / "shop.duckdb")


def query(db, sql):
    with duckdb.connect(str(db)) as con:
        return con.execute(sql).fetchall()


LATEST = "SELECT * FROM raw.orders QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY updated_at DESC) = 1"
FACT = "SELECT order_id, status, amount_cents, updated_at FROM"
REVENUE = """SELECT ordered_at::DATE, count(*), sum(amount_cents)::BIGINT, coalesce(sum(cents), 0)::BIGINT FROM fct_orders
              LEFT JOIN (SELECT order_id, sum(paid_cents) AS cents FROM raw.payments GROUP BY ALL) USING (order_id)
              WHERE status <> 'cancelled' GROUP BY ALL ORDER BY ALL"""


class Project:
    """A copy of the learner's dbt project with its own database."""

    def __init__(self, work, home):
        self.dir, self.db = home / "project", home / "shop.duckdb"
        shutil.copytree(work, self.dir, ignore=shutil.ignore_patterns("target", "logs", "*.duckdb*", "profiles.yml", "__pycache__"))
        (self.dir / "profiles.yml").write_text(f"shop: {{target: dev, outputs: {{dev: {{type: duckdb, path: '{sql_path(self.db)}', threads: 4}}}}}}", encoding="utf-8")
        land(self.db)

    def dbt(self, *args):
        """Run dbt and return the nodes that did not succeed, as {name: (type, status, message)}."""
        from dbt.cli.main import dbtRunner  # imported here: it takes seconds, and the other labs do not need it
        done = dbtRunner().invoke([*args, "--quiet", "--project-dir", str(self.dir), "--profiles-dir", str(self.dir), "--log-level", "none"])
        if done.exception or done.result is None:
            raise RuntimeError(f"dbt {args[0]} stopped: {done.exception}")
        return {r.node.name: (str(r.node.resource_type), str(r.status), " ".join((r.message or "").split())[:500])
                for r in done.result.results if str(r.status) not in ("success", "pass", "skipped", "no-op")}

    def model(self, name):
        found = sorted(self.dir.glob(f"models/**/{name}.sql"))
        if not found:
            raise FileNotFoundError(f"models/{name}.sql is missing")
        return found[0]

    def difference(self):
        """Orders that are missing or not in their latest version."""
        return {r[0] for r in set(query(self.db, f"{FACT} ({LATEST})")) ^ set(query(self.db, f"{FACT} fct_orders"))}

    def wrong_days(self):
        ours = query(self.db, "SELECT order_date, orders, revenue_cents, paid_cents FROM daily_revenue ORDER BY ALL")
        return sorted({str(r[0]) for r in set(ours) ^ set(query(self.db, REVENUE))})


def show(problems):
    return "; ".join(f"{name}: {status} {message}" for name, (_, status, message) in problems.items())


def some(items):
    return f", for example {sorted(items)[:4]}" if items else ""


def failed_tests(result):
    return sorted(name for name, (kind, status, _) in result.items() if kind in ("test", "unit_test") and status == "fail")


def check(work: Path, report):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # never touch the learner's evidence
        home = Path(tmp).resolve()
        shop = Project(work, home)
        problems, late, regressed = shop.dbt("run"), set(), False  # unit tests can only read the columns of tables that exist
        if problems:
            raise RuntimeError(f"dbt run failed: {show(problems)}")
        for night in (1, 2, 3, 4):
            load(shop.db, night)
            problems |= shop.dbt("build")
            wrong = shop.difference()
            regressed |= OUT_OF_ORDER in wrong
            late |= wrong - {OUT_OF_ORDER}
        report.ok("the build is green on correct data", not problems, f"not green in four nights: {show(problems) or 'none'}")
        report.ok("orders and changes that arrive late are not lost", not late, f"{len(late)} orders were missing or outdated in fct_orders after a nightly run{some(late)} (order {OUT_OF_ORDER} has its own check)")
        report.ok("a late old version does not replace a newer one", not regressed,
                  f"order {OUT_OF_ORDER}: its change of 08:00 arrives one night after its change of 12:00; fct_orders {'did not keep' if regressed else 'kept'} the one of 12:00")
        shop.dbt("run", "--select", "daily_revenue")  # dbt build skips it when a test on fct_orders fails
        days = shop.wrong_days()
        report.ok("daily_revenue matches the orders and the payments", not days, f"after four nights, {len(days)} days do not match fct_orders and raw.payments{some(days)}")

        with duckdb.connect(str(shop.db)) as con:
            before = con.execute(f"{FACT} fct_orders WHERE order_id = {UNTOUCHED}").fetchall()
            con.execute(f"UPDATE raw.orders SET amount_cents = amount_cents + 1 WHERE order_id = {UNTOUCHED}")
        shop.dbt("run", "--select", "+fct_orders")
        again = query(shop.db, f"{FACT} fct_orders WHERE order_id = {UNTOUCHED}") != before
        report.ok("a nightly run leaves old orders alone", not again, f"order {UNTOUCHED}, three weeks old and unchanged, was {'processed again: this run reads far more than three days' if again else 'not touched'}")

        load(shop.db, 4)
        shop.dbt("run", "--full-refresh")
        rebuilt = shop.difference()
        report.ok("a full refresh gives the same orders", not rebuilt, f"{len(rebuilt)} orders differ from the source after dbt run --full-refresh")

        # Changes that a colleague could make by accident. Finance must keep the last good table.
        revenue, original, reached = shop.model("daily_revenue"), shop.model("daily_revenue").read_text(encoding="utf-8"), []
        for what, change in (("revenue_cents renamed to revenue", "* RENAME (revenue_cents AS revenue)"), ("revenue_cents turned into text", "* REPLACE (revenue_cents::VARCHAR AS revenue_cents)")):
            revenue.write_text(f"SELECT {change} FROM (\n{original}\n) AS changed", encoding="utf-8")
            shop.dbt("run", "--full-refresh", "--select", "daily_revenue")
            if {f"{c} {t}" for c, t, *_ in query(shop.db, "DESCRIBE daily_revenue")} != set(COLUMNS):
                reached.append(what)
        report.ok("a renamed or retyped column never reaches Finance", not reached, f"the table must stay {', '.join(COLUMNS)}; it was different after: {', '.join(reached) or 'no change'}")

        # Put each old bug back and see whether a test of the learner fails.
        load(shop.db, 1)
        shutil.copy(LAB / "starter" / "models" / "daily_revenue.sql", revenue)
        caught = {"join": shop.dbt("build", "--full-refresh")}
        revenue.write_text(original, encoding="utf-8")

        load(shop.db, 4)  # the job did not run in nights 2 and 3
        shop.dbt("run", "--select", "+fct_orders")
        behind = shop.difference()
        report.ok("a run after two missed nights catches up", not behind, f"{len(behind)} orders were missing or outdated when night 4 ran directly after night 1{some(behind)}")

        shutil.copy(LAB / "starter" / "models" / "fct_orders.sql", shop.model("fct_orders"))
        load(shop.db, 2)
        shop.dbt("run", "--full-refresh")
        load(shop.db, 3)
        caught["filter"] = shop.dbt("build")
        for what, name in (("filter", "fct_orders"), ("join", "daily_revenue")):
            report.ok(f"your tests catch the old {what} when it comes back", failed_tests(caught[what]), f"with the old {name}.sql: {show(caught[what]) or 'the build is green and the numbers are wrong'}")
