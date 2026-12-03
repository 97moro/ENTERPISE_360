"""PostgreSQL connection helpers.

The project ships with a self-contained PostgreSQL server (the `pgserver`
package bundles the binaries), so the analytical database can be built and
queried on any machine without installing or configuring a database service.
A normal server works too: set E360_DSN and the helpers will use it instead.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg2
import psycopg2.extensions

from src.utils.config import DB_NAME, PGDATA

# Return NUMERIC as float: analytics code (numpy/pandas/sklearn) cannot operate
# on decimal.Decimal, and double precision is more than enough for this data.
psycopg2.extensions.register_type(
    psycopg2.extensions.new_type(psycopg2.extensions.DECIMAL.values, "DEC2FLOAT",
                                 lambda value, _curs: float(value) if value is not None else None)
)

_SERVER = None


def server():
    """Start (or reuse) the bundled PostgreSQL server."""
    global _SERVER
    if _SERVER is not None:
        return _SERVER
    import pgserver

    PGDATA.mkdir(parents=True, exist_ok=True)
    _SERVER = pgserver.get_server(str(PGDATA), cleanup_mode=None)
    return _SERVER


def dsn(database: str | None = None) -> str:
    """Return a connection string for the requested database."""
    database = database or "postgres"
    explicit = os.environ.get("E360_DSN")
    if explicit:
        params = psycopg2.extensions.parse_dsn(explicit)
        params["dbname"] = database
        return psycopg2.extensions.make_dsn(**params)
    return server().get_uri(database=database)


def ensure_database(name: str = DB_NAME) -> None:
    """Create the project database if it does not exist yet."""
    conn = psycopg2.connect(dsn("postgres"))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
            if cur.fetchone() is None:
                from psycopg2 import sql

                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    finally:
        conn.close()


@contextmanager
def connect(database: str | None = None, autocommit: bool = False) -> Iterator[psycopg2.extensions.connection]:
    database = database or DB_NAME
    ensure_database(database)
    conn = psycopg2.connect(dsn(database))
    try:
        conn.autocommit = autocommit
        yield conn
    finally:
        conn.close()


def run_sql_file(conn, path, params: dict | None = None) -> None:
    sql = path.read_text()
    if params:
        for key, value in params.items():
            sql = sql.replace("{" + key + "}", str(value))
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def query(sql: str, database: str | None = None):
    """Run a query and return (columns, rows)."""
    with connect(database) as conn, conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall() if cur.description else []
    return cols, rows


def to_df(sql: str, database: str | None = None):
    """Run a query and return a pandas DataFrame."""
    import pandas as pd

    cols, rows = query(sql, database)
    return pd.DataFrame(rows, columns=cols)
