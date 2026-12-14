import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

SEED_PRODUCTS = (
    ("KB-01", "机械键盘", "键盘与鼠标", "紧凑布局，适合日常办公和桌面搭配。", 29900, 36),
    ("MS-01", "无线鼠标", "键盘与鼠标", "轻巧便携，适合移动办公和日常使用。", 8900, 54),
    ("ST-01", "桌面支架", "桌面配件", "抬高屏幕，腾出桌面空间。", 12900, 24),
    ("HD-01", "降噪耳机", "音频设备", "适合通勤、专注办公和日常聆听。", 45900, 18),
)


@contextmanager
def connect(filename: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(filename, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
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
            CREATE TABLE IF NOT EXISTS products (
              sku TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
              description TEXT NOT NULL, price_cents INTEGER NOT NULL CHECK(price_cents > 0),
              stock INTEGER NOT NULL CHECK(stock >= 0), active INTEGER NOT NULL DEFAULT 1,
              image_url TEXT NOT NULL DEFAULT ''
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cart_items (
              customer_id TEXT NOT NULL, sku TEXT NOT NULL REFERENCES products(sku),
              quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 99),
              PRIMARY KEY(customer_id, sku)
            ) STRICT;
            """
        )
        db.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(orders)")}
        new_columns = {
            "customer_id": "TEXT", "stage": "TEXT", "checkout_key": "TEXT",
            "delivery": "TEXT", "shipping_cents": "INTEGER NOT NULL DEFAULT 0",
            "discount_cents": "INTEGER NOT NULL DEFAULT 0", "tracking": "TEXT",
        }
        for name, definition in new_columns.items():
            if name not in columns:
                db.execute(f"ALTER TABLE orders ADD COLUMN {name} {definition}")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS checkout_keys ON orders(customer_id, checkout_key)")
        db.execute("CREATE INDEX IF NOT EXISTS orders_customer ON orders(customer_id, confirmed_at)")
        db.executemany(
            """INSERT INTO products(sku, name, category, description, price_cents, stock)
            VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(sku) DO NOTHING""",
            SEED_PRODUCTS,
        )
