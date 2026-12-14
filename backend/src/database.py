import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def connect(filename: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(filename, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def initialize(filename: Path) -> None:
    filename.parent.mkdir(parents=True, exist_ok=True)
    with connect(filename) as db:
        db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS orders (
              id TEXT PRIMARY KEY,
              order_no TEXT NOT NULL UNIQUE,
              items TEXT NOT NULL,
              total_cents INTEGER NOT NULL CHECK (total_cents > 0),
              created_at TEXT NOT NULL,
              confirmed_at TEXT
            ) STRICT;
            CREATE INDEX IF NOT EXISTS orders_confirmed_at ON orders(confirmed_at DESC);
            CREATE TABLE IF NOT EXISTS extensions (
              kind TEXT NOT NULL CHECK (kind IN ('mcp', 'skill')),
              name TEXT NOT NULL,
              enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
              config TEXT NOT NULL,
              PRIMARY KEY (kind, name)
            ) STRICT;
            """
        )
