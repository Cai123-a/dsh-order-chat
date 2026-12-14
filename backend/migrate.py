"""Copy a stopped SQLite store into a fresh PostgreSQL database."""
import argparse
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from .src.settings import read_config
from .src.database import initialize, connect
from .src.postgres import Postgres

TABLES = ("ontology_versions", "members", "products", "orders", "cart_items", "after_sales", "stock_movements", "ledger",
          "events", "audit", "coupons", "reviews", "tickets", "payments", "refund_jobs", "conversations", "extensions", "releases")


def transfer(source, destination):
    if not source.is_file() or not isinstance(destination, Postgres):
        raise ValueError("请提供有效的 SQLite 路径及 PostgreSQL 目标配置。")
    with TemporaryDirectory() as temp:
        copy = Path(temp) / "snapshot.sqlite"
        with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(copy)) as snapshot:
            original.backup(snapshot)
        initialize(copy, seed=False)
        initialize(destination, seed=False)
        with connect(copy) as src, connect(destination) as dst:
            dst.execute("BEGIN IMMEDIATE")
            for table in TABLES:
                if dst.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise ValueError("目标库已有数据，请使用空数据库。")
                columns = [row["name"] for row in src.execute(f"PRAGMA table_info({table})")]
                if table in ("orders", "after_sales"):
                    columns.insert(0, "rowid")
                fields = ",".join(columns)
                placeholders = ",".join("?" for _ in columns)
                count = 0
                for row in src.execute(f"SELECT {fields} FROM {table}"):
                    dst.execute(f"INSERT INTO {table} ({fields}) VALUES ({placeholders})", tuple(row))
                    count += 1
                if dst.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] != count:
                    raise ValueError("迁移行数不符")
                for column in ("id", "rowid"):
                    if column in columns and count:
                        seq = dst.execute("SELECT pg_get_serial_sequence(?,?) AS seq", (table, column)).fetchone()["seq"]
                        if seq:
                            dst.execute(f"SELECT setval(CAST(? AS regclass),max({column})) FROM {table}", (seq,))
                print(table, count)
            for table, field in (("orders","total_cents"), ("products","stock"), ("ledger","amount")):
                sql = f"SELECT coalesce(sum({field}),0) AS total FROM {table}"
                if src.execute(sql).fetchone()["total"] != dst.execute(sql).fetchone()["total"]:
                    raise ValueError("迁移金额或库存不符")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    transfer(parser.parse_args().source, read_config().filename)
