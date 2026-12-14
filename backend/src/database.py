import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .postgres import Postgres, StoreConnection, open_store

SEED_PRODUCTS = (
    ("KB-01", "机械键盘", "键盘与鼠标", "紧凑布局，适合日常办公和桌面搭配。", 29900, 36),
    ("MS-01", "无线鼠标", "键盘与鼠标", "轻巧便携，适合移动办公和日常使用。", 8900, 54),
    ("ST-01", "桌面支架", "桌面配件", "抬高屏幕，腾出桌面空间。", 12900, 24),
    ("HD-01", "降噪耳机", "音频设备", "适合通勤、专注办公和日常聆听。", 45900, 18),
)


@contextmanager
def connect(filename: Path) -> Iterator[sqlite3.Connection]:
    if isinstance(filename, Postgres):
        with open_store(filename) as connection:
            yield StoreConnection(connection)
        return
    with closing(sqlite3.connect(filename, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        yield db


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def record_stock(db: sqlite3.Connection, sku: str, delta: int, balance: int, reason: str,
                 order_no: str | None = None, case_id: str | None = None) -> None:
    if delta:
        db.execute(
            """INSERT INTO stock_movements(sku, delta, balance, reason, order_no, case_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (sku, delta, balance, reason, order_no, case_id, utc_now()),
        )


def change_stock(db: sqlite3.Connection, sku: str, delta: int, reason: str, order_no: str,
                 case_id: str | None = None) -> None:
    row = db.execute("UPDATE products SET stock=stock+? WHERE sku=? RETURNING stock", (delta, sku)).fetchone()
    if row is None:
        raise RuntimeError("Order references a missing product")
    record_stock(db, sku, delta, row["stock"], reason, order_no, case_id)


def initialize(filename: Path | Postgres, *, seed=True) -> None:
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
            CREATE TABLE IF NOT EXISTS stock_movements (
              id INTEGER PRIMARY KEY,
              sku TEXT NOT NULL REFERENCES products(sku),
              delta INTEGER NOT NULL CHECK(delta <> 0),
              balance INTEGER NOT NULL CHECK(balance >= 0),
              reason TEXT NOT NULL,
              order_no TEXT, case_id TEXT, created_at TEXT NOT NULL
            ) STRICT;
            CREATE INDEX IF NOT EXISTS movement_sku_id ON stock_movements(sku, id DESC);
            CREATE TABLE IF NOT EXISTS after_sales (
              id TEXT PRIMARY KEY,
              order_id TEXT NOT NULL REFERENCES orders(id),
              kind TEXT NOT NULL CHECK(kind IN ('cancel_paid', 'return')),
              state TEXT NOT NULL CHECK(state IN ('pending', 'awaiting_shipment', 'in_transit', 'refunded', 'rejected')),
              reason TEXT NOT NULL,
              note TEXT NOT NULL DEFAULT '',
              return_address TEXT NOT NULL DEFAULT '',
              tracking TEXT,
              refund_cents INTEGER NOT NULL DEFAULT 0 CHECK(refund_cents >= 0),
              restocked INTEGER CHECK(restocked IN (0, 1)),
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            ) STRICT;
            CREATE UNIQUE INDEX IF NOT EXISTS active_after_sale ON after_sales(order_id) WHERE state <> 'rejected';
            CREATE INDEX IF NOT EXISTS after_sale_order ON after_sales(order_id, created_at DESC);
            """
        )
        db.execute("BEGIN IMMEDIATE")
        query = "PRAGMA table_info(orders)"
        if isinstance(db, StoreConnection):
            query = """SELECT column_name AS name FROM information_schema.columns
                       WHERE table_schema=current_schema() AND table_name='orders'"""
        columns = {row["name"] for row in db.execute(query)}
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
        from .migrations import migrate
        migrate(db)
        opening = db.execute(
            """SELECT sku, stock FROM products
            WHERE stock > 0 AND NOT EXISTS (SELECT 1 FROM stock_movements WHERE stock_movements.sku=products.sku)"""
        ).fetchall()
        for row in opening:
            record_stock(db, row["sku"], row["stock"], row["stock"], "opening_balance")
        if not seed:
            return
        for item in SEED_PRODUCTS:
            row = db.execute(
                """INSERT INTO products(sku, name, category, description, price_cents, stock)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(sku) DO NOTHING RETURNING sku, stock""",
                item,
            ).fetchone()
            if row is not None:
                record_stock(db, row["sku"], row["stock"], row["stock"], "initial")
