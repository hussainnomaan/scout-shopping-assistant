"""A tiny SQL adapter so Scout's own tables (accounts, sessions, thread registry) run on SQLite locally
and on Postgres when deployed (DATABASE_URL). LangGraph's checkpointer and store have their own drivers.

Queries are written once with "?" placeholders; the Postgres wrapper converts them and borrows a pooled
connection per statement, so a connection the database closed while idle is replaced transparently.
"""
from __future__ import annotations

import sqlite3


class PostgresConn:
    dialect = "postgres"

    def __init__(self, pool):
        import psycopg
        self.pool = pool
        self.IntegrityError = psycopg.errors.IntegrityError

    def execute(self, sql, params=()):
        with self.pool.connection() as conn:
            cur = conn.execute(sql.replace("?", "%s"), params)
            rows = cur.fetchall() if cur.description else []
        return _Result(rows)

    def commit(self):
        pass  # autocommit


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def dialect(conn):
    return getattr(conn, "dialect", "sqlite")


def integrity_errors(conn):
    return (sqlite3.IntegrityError,) + ((conn.IntegrityError,) if dialect(conn) == "postgres" else ())


def blob(conn):
    return "BYTEA" if dialect(conn) == "postgres" else "BLOB"


def columns(conn, table):
    if dialect(conn) == "postgres":
        return {r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name=?", (table,)).fetchall()}
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def as_bytes(value):
    return bytes(value) if isinstance(value, (memoryview, bytearray)) else value
