import datetime as dt
import hashlib
import random
import re
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import quote, unquote

import duckdb

from common import fill, load, sql_path

STARTER_FAILS = {
    "analytics: no name, email, phone or customer id",
    "analytics: nobody can work out a pseudonym without the key",
    "a new column stays inside until someone decides",
    "support: only customers of its own region, in every table",
    "partner: no group of fewer than ten customers",
    "erase: the person is gone from every table",
    "erase: the log is proof and does not name the person",
    "a restored backup does not bring the person back",
}
NEEDS = {  # the columns that the readers of each file rely on
    "analytics": {"customers": ["person", "region"], "orders": ["person", "order_date", "amount_cents"],
                  "web_events": ["person", "event_at", "page"], "tickets": ["person", "opened_on", "topic"]},
    "support": {"customers": ["customer_id", "full_name", "email", "phone"], "orders": ["customer_id", "order_date", "amount_cents", "delivery_note"],
                "tickets": ["customer_id", "opened_on", "topic", "body"]},
    "partner": {"segments": ["region", "birth_decade", "customers", "revenue_cents"]},
}
KEY, OTHER_KEY = b"lab-key-1f0c9a7e55d24b", b"another-key-83b2c6d1e04f"
SOURCES = ("customers", "orders", "tickets", "web_events", "campaign_may")
FAMILY = ["Nguyen", "Tran", "Pham", "Hoang", "Vuong", "Dang", "Schmidt", "Fischer", "Rossi", "Silva", "Kowalski", "Okafor"]
GIVEN = ["Minh Chau", "Thanh Ha", "Quoc Bao", "Thu Trang", "Duc Anh", "Hai Yen", "Gia Han", "Tuan Kiet", "Ngoc Lan", "Bao Long",
         "Anna Lena", "Karl Emil", "Maria Pia", "Luca Elio", "Joao Pedro", "Ana Clara", "Jan Pawel", "Zofia Ewa", "Chidi Emeka", "Ada Ngozi"]
DAY = dt.date(2026, 5, 1)


def warehouse(con, seed=31):
    """Create the warehouse. Return the two customers who will ask for erasure."""
    rng = random.Random(seed)
    names = [f"{g} {f}" for f in FAMILY for g in GIVEN]
    ids, phones = rng.sample(range(4_100_000, 4_999_999), len(names)), rng.sample(range(900_000_000, 989_999_999), len(names))
    customers, orders, tickets, events, campaign = [], [], [], [], []
    for i, (name, customer, number) in enumerate(zip(names, ids, phones)):
        n = str(number)
        customers.append((customer, name, f"{name.replace(' ', '.').lower()}{i}@example.com", f"+84 {n[:3]} {n[3:6]} {n[6:]}",
                          ("north", "central", "south")[i % 3], rng.choice([1950, 1960, 1970, 1970, 1980, 1980, 1980, 1990, 1990, 1990, 1990, 2000]) + rng.randrange(10)))
    for customer, name, email, phone, region, _ in customers:
        local = "0" + phone[4:].replace(" ", ".")
        for _ in range(rng.randint(1, 7)):
            note = rng.choice([None, None, None, "Leave it with the neighbour", f"Call {local} on arrival"])
            orders.append((len(orders) + 1, customer, DAY + dt.timedelta(days=rng.randrange(30)), rng.randrange(1000, 20000, 50), note))
        for _ in range(rng.randint(1, 4)):
            page = rng.choice(["/", "/cart", "/shoes", "/bags", f"/unsubscribe?email={quote(email)}", "/search?q=boots"])
            events.append((len(events) + 1, customer, dt.datetime(2026, 5, 1) + dt.timedelta(minutes=rng.randrange(43200)), page))
        if rng.random() < 0.3:
            body = rng.choice(["Where is my parcel?", f"This is {name}. Please call me on {local}.", f"My address has changed, write to {email}.", "The size is wrong."])
            tickets.append((len(tickets) + 1, customer, DAY + dt.timedelta(days=rng.randrange(30)), rng.choice(["delivery", "return", "account"]), body))
        if rng.random() < 0.4:
            campaign.append((email.title(), f"MAY-{rng.randrange(10**6):06}"))  # typed by hand, so upper and lower case differ

    # One customer whose data is in every place where it can hide, and a neighbour in the same region who mentions them.
    (customer, name, email, phone, *_), neighbour = customers[100], customers[103][0]
    orders.append((len(orders) + 1, neighbour, DAY, 5100, f"If I am out, ring at {name}"))
    orders.append((len(orders) + 1, customer, DAY, 4200, f"Ring twice, {name}"))
    events.append((len(events) + 1, customer, dt.datetime(2026, 5, 2, 9), f"/unsubscribe?email={quote(email)}"))
    tickets.append((len(tickets) + 1, customer, DAY, "account", f"Please delete my account {email}."))
    tickets.append((len(tickets) + 1, neighbour, DAY, "delivery", f"I took the parcel for {name}."))
    tickets.append((len(tickets) + 1, neighbour, DAY, "delivery", f"My neighbour waits for a call on 0{phone[4:].replace(' ', '-')}."))
    campaign = [row for row in campaign if row[0].lower() != email] + [(email.title(), "MAY-777777")]

    con.execute("CREATE TABLE customers (customer_id BIGINT, full_name VARCHAR, email VARCHAR, phone VARCHAR, region VARCHAR, birth_year INTEGER)")
    con.execute("CREATE TABLE orders (order_id BIGINT, customer_id BIGINT, order_date DATE, amount_cents BIGINT, delivery_note VARCHAR)")
    con.execute("CREATE TABLE tickets (ticket_id BIGINT, customer_id BIGINT, opened_on DATE, topic VARCHAR, body VARCHAR)")
    con.execute("CREATE TABLE web_events (event_id BIGINT, customer_id BIGINT, event_at TIMESTAMP, page_url VARCHAR)")
    con.execute("CREATE TABLE campaign_may (email VARCHAR, voucher VARCHAR)")
    con.execute("CREATE TABLE erasure_log (customer_id BIGINT, erased_at TIMESTAMP, details VARCHAR)")
    for table, rows in zip(SOURCES, (customers, orders, tickets, events, campaign)):
        fill(con, table, rows)
    con.execute("INSERT INTO erasure_log VALUES (4000017, '2026-03-02 09:30:00', 'customers, orders, tickets')")  # erased long ago
    return [customers[100][:4], customers[5][:4]]


def setup(work: Path):
    (work / "warehouse.duckdb").unlink(missing_ok=True)
    with duckdb.connect(str(work / "warehouse.duckdb")) as con:
        warehouse(con)


def columns(con):
    """Yield (table, column, distinct values as text) for every column in the database."""
    for schema, table, column in con.execute("""SELECT table_schema, table_name, column_name FROM information_schema.columns
                                                WHERE table_catalog = current_database() ORDER BY ALL""").fetchall():
        yield table, column, [r[0] for r in con.execute(f'SELECT DISTINCT "{column}"::VARCHAR FROM "{schema}"."{table}" WHERE "{column}" IS NOT NULL').fetchall()]


def prepare(values):
    """Texts as a search needs them: lower case, phone numbers without separators, and whole words."""
    text = "\n".join(unquote(v).lower() for v in values)
    return text, "\n".join(re.sub(r"[\s().-]", "", v) for v in values), set(re.findall(r"[0-9a-z]+", text))


def mentions(prepared, person):
    (text, digits, words), (customer, name, email, phone) = prepared, person
    return name.lower() in text or email.split("@")[0] in text or phone.replace(" ", "")[3:] in digits or str(customer) in words


def find_people(con, people):
    """Search every column for these people. Return {table.column: number of people found}."""
    found = {}
    for table, column, values in columns(con):
        prepared = prepare(values)
        if hits := sum(mentions(prepared, person) for person in people):
            found[f"{table}.{column}"] = hits
    return found


def others(con, gone):
    """Every value that belongs to somebody else, except texts that mention one of these people."""
    ids, emails = {p[0] for p in gone}, {p[2] for p in gone}
    return {(table, row[0], i, str(value)) for table in SOURCES for row in con.execute(f"FROM {table}").fetchall()
            if not ids & set(row[:2]) and str(row[0]).lower() not in emails
            for i, value in enumerate(row) if not any(mentions(prepare([str(value)]), p) for p in gone)}


def show(found):
    return ", ".join(f"{place} ({n})" for place, n in found.items()) or "nothing"


def new_warehouse(folder):
    con = duckdb.connect(str(Path(tempfile.mkdtemp(dir=folder)) / "warehouse.duckdb"))  # a file with the name it has in publish.py
    return con, warehouse(con)


def run(con, job, *args):
    """Every job gets a new session, as in publish.py: temporary tables do not survive it."""
    with con.cursor() as session:
        job(session, *args)


class Shares:
    """Runs a job of the learner with an empty file and opens that file the way its audience does."""

    def __init__(self, share, folder):
        self.share, self.folder, self.count = share, folder, 0

    def read(self, con, audience, *args):
        self.count += 1
        path = self.folder / f"share{self.count}.duckdb"
        con.execute(f"ATTACH '{sql_path(path)}' AS share")
        run(con, getattr(self.share, audience), *args)
        con.execute("DETACH share")
        file = duckdb.connect(str(path), read_only=True)
        have = set(file.execute("SELECT table_name, column_name FROM information_schema.columns").fetchall())
        if missing := [f"{t}.{c}" for t, names in NEEDS[audience].items() for c in names if (t, c) not in have]:
            raise RuntimeError(f"the readers of the {audience} file need these columns, which are not in it: {', '.join(missing)}")
        return file


def guesses(people, ids=True):
    """What someone with a customer list, but without the key, can calculate."""
    for customer, name, email, phone in people:
        for value in [name, email, email.upper(), phone, phone.replace(" ", "")] + [str(customer)] * ids:
            for method in ("md5", "sha1", "sha256", "sha512"):
                yield hashlib.new(method, value.encode()).hexdigest()[:12]


def behaviour(con, person, page):
    """Orders, revenue, pages and tickets per person, without saying who it is."""
    return con.execute(f"""
        SELECT region, coalesce(o.n, 0), coalesce(o.cents, 0)::BIGINT, coalesce(e.pages, []), coalesce(t.topics, []) FROM customers c
        LEFT JOIN (SELECT {person}, count(*) AS n, sum(amount_cents) AS cents FROM orders GROUP BY ALL) o USING ({person})
        LEFT JOIN (SELECT {person}, list_sort(list(split_part({page}, '?', 1) || event_at)) AS pages FROM web_events GROUP BY ALL) e USING ({person})
        LEFT JOIN (SELECT {person}, list_sort(list(topic || opened_on)) AS topics FROM tickets GROUP BY ALL) t USING ({person}) ORDER BY ALL""").fetchall()


def money(con):
    return con.execute("SELECT order_date, count(*), sum(amount_cents)::BIGINT FROM orders GROUP BY ALL ORDER BY ALL").fetchall()


def check(work: Path, report):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        share = load(work / "share.py")
        shares = Shares(share, Path(tmp).resolve())
        con, gone = new_warehouse(tmp)
        people = con.execute("SELECT customer_id, full_name, email, phone FROM customers").fetchall()

        file = shares.read(con, "analytics", KEY)
        report.ok("analytics: no name, email, phone or customer id", not (found := find_people(file, people)), f"people found in the file, by column: {show(found)}")
        everything = "\n".join(v for *_, values in columns(file) for v in values).lower()
        guessed = sum(g in everything for g in guesses(people))
        first = dict(file.execute("SELECT person, region FROM customers").fetchall())
        other = shares.read(new_warehouse(tmp)[0], "analytics", OTHER_KEY).execute("SELECT person FROM customers").fetchall()
        same = sum(p in first for (p,) in other)
        exposed = KEY.decode() in everything or KEY.hex() in everything
        report.ok("analytics: nobody can work out a pseudonym without the key", not guessed and not same and not exposed,
                  f"{guessed} values are plain hashes of a customer's data; {same} pseudonyms stay the same with another key{'; the key itself is in the file' if exposed else ''}")
        again = shares.read(con, "analytics", KEY).execute("SELECT person FROM customers").fetchall()
        kept = len({p for (p,) in again if p in first})
        useful = behaviour(file, "person", "page") == behaviour(con, "customer_id", "page_url")
        report.ok("analytics: every customer can still be followed", useful and kept == len(people),
                  f"orders, pages and tickets per person {'match' if useful else 'do not match'} the warehouse; {kept} of {len(people)} pseudonyms are the same the next night")

        north = shares.read(con, "support", "north")
        inside = {r[0] for r in con.execute("SELECT customer_id FROM customers WHERE region = 'north'").fetchall()}
        outside, wrong = {}, []
        for table, names in NEEDS["support"].items():
            theirs, ours = (c.execute(f"SELECT {', '.join(names)} FROM {table}").fetchall() for c in (north, con))
            outside[table] = len({row[0] for row in theirs} - inside)
            if Counter(row for row in theirs if row[0] in inside) != Counter(row for row in ours if row[0] in inside):
                wrong.append(table)
        report.ok("support: only customers of its own region, in every table", not any(outside.values()), f"customers of other regions in the file for the north, by table: {outside}")
        report.ok("support: contact details, orders and tickets are complete", not wrong, f"tables that differ from the warehouse for the {len(inside)} customers in the north: {', '.join(wrong) or 'none'}")

        segments = shares.read(con, "partner").execute("SELECT region, birth_decade, customers, revenue_cents FROM segments ORDER BY ALL").fetchall()
        truth = con.execute("""SELECT region, birth_year // 10 * 10, count(DISTINCT customer_id), sum(amount_cents)::BIGINT
                               FROM orders JOIN customers USING (customer_id) GROUP BY ALL ORDER BY ALL""").fetchall()
        large, sizes = [r for r in truth if r[2] >= 10], {r[:2]: r[2] for r in truth}
        shown = [f"{r[0]} {r[1]} ({sizes.get(r[:2], 'not a group')})" for r in segments if sizes.get(r[:2], 0) < 10]
        report.ok("partner: no group of fewer than ten customers", not shown, f"rows that must not be in the file, with their number of customers: {', '.join(shown) or 'none'}")
        missing = [f"{r[0]} {r[1]}" for r in large if r not in segments]
        report.ok("partner: every larger group is there and right", not missing, f"missing or wrong: {', '.join(missing) or 'none'} of {len(large)} groups")

        changed, _ = new_warehouse(tmp)
        for table, column in (("customers", "national_id"), ("orders", "card_number"), ("tickets", "caller_ip"), ("web_events", "device_id")):
            changed.execute(f"ALTER TABLE {table} ADD COLUMN {column} VARCHAR DEFAULT 'secret'")
        leaked = [f"{audience}: {table}.{column}" for audience, arg in (("analytics", KEY), ("support", "north"))
                  for table, column, values in columns(shares.read(changed, audience, arg)) if "secret" in values]
        report.ok("a new column stays inside until someone decides", not leaked, f"columns that were added to the warehouse today and left it at once: {', '.join(leaked) or 'none'}")

        def traces():
            return [place for place in find_people(con, gone) if not place.startswith("erasure_log.")]

        for table in SOURCES:
            con.execute(f"CREATE TEMP TABLE backup_{table} AS FROM {table}")
        before, belongings = money(con), others(con, gone)
        for customer, *_ in gone:
            run(con, share.erase, customer)
        who = " and ".join(str(p[0]) for p in gone)
        report.ok("erase: the person is gone from every table", not (found := traces()), f"customers {who} asked for it; they are still in: {', '.join(found) or 'no table'}")
        file = shares.read(con, "analytics", KEY)
        books, analysts = money(con) == before, money(file) == before
        lost = sorted({f"{table} (column {i + 1})" for table, _, i, _ in belongings - others(con, gone)})
        moved = sum(first.get(p) != r for p, r in file.execute("SELECT person, region FROM customers WHERE region IS NOT NULL").fetchall())
        report.ok("erase: revenue and other customers stay", books and analysts and not lost and not moved,
                  f"revenue per day {'is unchanged' if books else 'has changed'} in the warehouse and {'is unchanged' if analysts else 'has changed'} in the analytics file; "
                  f"data of other customers that was changed or lost: {', '.join(lost) or 'none'}; pseudonyms in the analytics file that were not there before: {moved}")
        log = con.execute("SELECT * FROM erasure_log").fetchall()
        proven = all(any(row[0] == p[0] and row[1] for row in log) for p in gone)
        details = prepare([str(row[1:]) for row in log])
        named = any(mentions(details, ("", *p[1:])) for p in gone) or any(g in details[0] for g in guesses(gone, ids=False))
        report.ok("erase: the log is proof and does not name the person", proven and not named,
                  f"{'every erasure is' if proven else 'not every erasure is'} in the log with its time; its text {'contains' if named else 'does not contain'} a name, email or phone, or a plain hash of one")

        for table in SOURCES:
            con.execute(f"CREATE OR REPLACE TABLE {table} AS FROM backup_{table}")
        run(con, share.after_restore)
        found = traces()
        report.ok("a restored backup does not bring the person back", not found and money(con) == before,
                  f"after the restore, customers {who} are in: {', '.join(found) or 'no table'}; revenue per day {'is unchanged' if money(con) == before else 'has changed'}")
