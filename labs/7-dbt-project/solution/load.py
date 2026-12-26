"""Bring the raw tables to the state after night N:  python load.py 2"""
import sys

import duckdb

night = int(sys.argv[1])
with duckdb.connect("shop.duckdb") as con:
    for table in ("orders", "payments"):
        con.execute(f"CREATE OR REPLACE TABLE raw.{table} AS SELECT * EXCLUDE (night) FROM landing.{table} WHERE night <= {night}")
        print(f"raw.{table}: {con.execute(f'SELECT count(*) FROM raw.{table}').fetchone()[0]} rows after night {night} of 4")
