from pathlib import Path

import duckdb

from common import sql_path

STARTER_FAILS = {"one customer's week reads at most 10 percent of the starter's bytes", "one day of revenue reads at most 10 percent of the starter's bytes"}
MAX_FILES = 60
QUERIES = {
    "one customer's week": (["event_date", "customer_id", "amount_cents"], {"event_date": ("2026-04-10", "2026-04-16"), "customer_id": (1234, 1234)}),
    "one day of revenue": (["event_date", "country", "amount_cents"], {"event_date": ("2026-04-20", "2026-04-20")}),
}
EVENTS = """
    SELECT i AS event_id,
           DATE '2026-04-01' + (hash(i + 7) % 30)::INT AS event_date,
           (hash(i * 3) % 5000)::INT AS customer_id,
           ['VN', 'JP', 'DE', 'US', 'BR'][1 + (hash(i * 5) % 5)::INT] AS country,
           (100 + hash(i * 11) % 90000)::BIGINT AS amount_cents
    FROM range(600000) r(i)
"""


def write(folder: Path, sql):
    """Run a layout script against a fresh events table, writing into folder/lake."""
    con = duckdb.connect()
    con.execute("SET threads = 1")  # one writer, so the file layout is the same on every machine
    con.execute(f"CREATE TABLE events AS {EVENTS}")
    (folder / "lake").mkdir(parents=True, exist_ok=True)
    con.execute(sql.replace("{lake}", sql_path(folder / "lake")))
    return con


def scanned_bytes(con, folder: Path, columns, ranges):
    """Compressed bytes of the column chunks a reader must fetch: files pruned by partition folder, row groups by min/max."""
    glob = sql_path(folder / "lake" / "**" / "*.parquet")
    chunks = con.execute(f"SELECT file_name, row_group_id, path_in_schema, stats_min_value, stats_max_value, total_compressed_size FROM parquet_metadata('{glob}')").fetchall()
    groups = {}
    for file, group, column, low, high, size in chunks:
        groups.setdefault((file, group), {})[column] = (low, high, size)
    total = 0
    for (file, _), cols in groups.items():
        folders = dict(p.split("=", 1) for p in Path(file).parts if "=" in p)
        for column, (first, last) in ranges.items():
            low, high = (folders[column],) * 2 if column in folders else cols[column][:2]
            if type(first)(high) < first or type(first)(low) > last:
                break
        else:
            total += sum(cols[c][2] for c in columns if c in cols)
    return total


def check(work: Path, report):
    import shutil
    import tempfile
    starter = (Path(__file__).parent / "starter" / "layout.sql").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = write(Path(tmp), starter)
        baseline = {name: scanned_bytes(base, Path(tmp), *q) for name, q in QUERIES.items()}
        base.close()

    shutil.rmtree(work / "lake", ignore_errors=True)
    con = write(work, (work / "layout.sql").read_text(encoding="utf-8"))
    glob = sql_path(work / "lake" / "**" / "*.parquet")
    totals = "SELECT count(*), sum(event_id), sum(amount_cents), sum(hash(event_date::DATE, customer_id::INT, country)) FROM "
    same = con.execute(totals + f"read_parquet('{glob}', hive_partitioning = true)").fetchone() == con.execute(totals + "events").fetchone()
    report.ok("the data is unchanged", same, "row count, sums and a hash over the columns compared with the source table")
    files = con.execute(f"SELECT count(*) FROM glob('{glob}')").fetchone()[0]
    report.ok(f"at most {MAX_FILES} files", files <= MAX_FILES, f"{files} files")
    for name, query in QUERIES.items():
        used = scanned_bytes(con, work, *query)
        report.ok(f"{name} reads at most 10 percent of the starter's bytes", used <= 0.1 * baseline[name],
                  f"{used / 1024:,.0f} KiB instead of {baseline[name] / 1024:,.0f} KiB ({used / baseline[name]:.1%})")
