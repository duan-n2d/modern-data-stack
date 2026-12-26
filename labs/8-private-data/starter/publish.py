"""Write the three files from warehouse.duckdb and show what is in them:  python publish.py"""
import sys
from pathlib import Path

import duckdb

import share

sys.stdout.reconfigure(encoding="utf-8")  # for Windows, when the output goes to a file

JOBS = {"analytics": lambda con: share.analytics(con, b"a key for trying things out"),
        "support_north": lambda con: share.support(con, "north"),
        "partner": share.partner}

for name, job in JOBS.items():
    Path(f"{name}.duckdb").unlink(missing_ok=True)
    with duckdb.connect("warehouse.duckdb") as con:
        con.execute(f"ATTACH '{name}.duckdb' AS share")
        job(con)
    with duckdb.connect(f"{name}.duckdb", read_only=True) as con:
        for (table,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall():
            print(f"\n{name}.duckdb, table {table}")
            print(con.sql(f"SELECT * FROM {table} LIMIT 5"))
