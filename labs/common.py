"""Helpers shared by the lab runner and the checks."""
import importlib.util
import sys


def load(path):
    """Import a Python file by path, without caching, so edits are always picked up."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


def sql_path(path):
    """A path to put between single quotes in SQL. Folder names can contain an apostrophe."""
    return path.as_posix().replace("'", "''")


def fill(con, table, rows):
    """Insert all rows with one statement. DuckDB runs executemany row by row, which is far slower."""
    types = [r[1] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    con.execute(f"INSERT INTO {table} SELECT " + ", ".join(f"unnest(?::{t}[])" for t in types), [list(c) for c in zip(*rows)])
