"""PostgreSQL dialect for the shared parameterized store queries."""
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


@dataclass(frozen=True)
class Postgres:
    parent: Path
    dsn: str = field(repr=False)


class StoreConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        if sql == "BEGIN IMMEDIATE":
            # Keep transactions involving multiple tables serialized across processes.
            return self.connection.execute("SELECT pg_advisory_xact_lock(454231)")
        query = sql.replace("?", "%s").replace("customer_id IS %s", "customer_id IS NOT DISTINCT FROM %s")
        query = query.replace("instr(order_no,%s)", "strpos(order_no,%s)")
        query = query.replace("min(99,", "least(99,")
        if query.lstrip().startswith(("CREATE TABLE", "ALTER TABLE")):
            query = query.replace("INTEGER PRIMARY KEY", "BIGSERIAL PRIMARY KEY").replace("INTEGER", "BIGINT")
            if query.startswith("CREATE TABLE IF NOT EXISTS orders (") or query.startswith("CREATE TABLE IF NOT EXISTS after_sales ("):
                query = query.replace("(", "(rowid BIGSERIAL,", 1)
        values = tuple(int(p) if isinstance(p, bool) else p for p in params)
        return self.connection.execute(query, values)

    def executescript(self, script):
        self.execute("BEGIN IMMEDIATE")
        self.execute("CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY)")
        for statement in script.replace(") STRICT", ")").split(";"):
            sql = statement.strip()
            if sql and not sql.startswith("PRAGMA"):
                self.execute(sql)


def open_store(location):
    return psycopg.connect(location.dsn, row_factory=dict_row, connect_timeout=5)
