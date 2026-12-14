import json
from datetime import datetime, timedelta, timezone

from .postgres import StoreConnection
from .database import change_stock, connect, utc_now


def deadline():
    return (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def migrate(db):
    if isinstance(db, StoreConnection):
        version = db.execute("SELECT coalesce(max(version),0) AS version FROM schema_versions").fetchone()["version"]
    else:
        version = db.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        initial(db)
    if version < 2:
        db.execute("""CREATE TABLE payments(order_no TEXT PRIMARY KEY, session TEXT UNIQUE, intent TEXT UNIQUE,
            amount INTEGER, state TEXT, created TEXT)""")
        db.execute("""CREATE TABLE refund_jobs(reference TEXT PRIMARY KEY, order_no TEXT, amount INTEGER,
            state TEXT, remote TEXT, created TEXT, attempts INTEGER DEFAULT 0)""")
    if version < 3:
        db.execute("""CREATE TABLE tickets(id INTEGER PRIMARY KEY,customer TEXT,question TEXT,answer TEXT,created TEXT)""")
        db.execute("CREATE INDEX ticket_customer ON tickets(customer,id)")
    if version < 4:
        db.execute("ALTER TABLE extensions ADD COLUMN audience TEXT NOT NULL DEFAULT 'all'")
    if version < 5:
        db.execute("""CREATE TABLE ontology_versions(
            id INTEGER PRIMARY KEY, model TEXT NOT NULL, actor TEXT NOT NULL, created TEXT NOT NULL)""")
        if isinstance(db, StoreConnection):
            db.execute("INSERT INTO schema_versions VALUES(5)")
        else:
            db.execute("PRAGMA user_version=5")


def initial(db):
    statements = """
    CREATE TABLE members(id TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL, digest TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'customer', address TEXT);
    CREATE TABLE sessions(token TEXT PRIMARY KEY, member TEXT REFERENCES members(id), expires INTEGER NOT NULL);
    CREATE TABLE audit(id INTEGER PRIMARY KEY, actor TEXT, operation TEXT, status INTEGER, created TEXT);
    CREATE TABLE conversations(id INTEGER PRIMARY KEY, customer TEXT, message TEXT, answer TEXT);
    CREATE INDEX conversation_owner ON conversations(customer,id);
    ALTER TABLE orders ADD COLUMN expires TEXT;
    ALTER TABLE orders ADD COLUMN coupon TEXT;
    CREATE INDEX due_orders ON orders(stage,expires);
    ALTER TABLE after_sales ADD COLUMN lines TEXT;
    DROP INDEX IF EXISTS active_after_sale;
    CREATE UNIQUE INDEX active_after_sale ON after_sales(order_id) WHERE state IN ('pending','awaiting_shipment','in_transit');
    CREATE TABLE ledger(reference TEXT PRIMARY KEY, order_no TEXT, amount INTEGER, source TEXT, created TEXT);
    CREATE TABLE events(id INTEGER PRIMARY KEY, order_no TEXT, event TEXT, created TEXT);
    CREATE INDEX event_order ON events(order_no,id);
    ALTER TABLE products ADD COLUMN family TEXT NOT NULL DEFAULT '';
    ALTER TABLE products ADD COLUMN variant TEXT NOT NULL DEFAULT '';
    CREATE TABLE coupons(code TEXT PRIMARY KEY, minimum INTEGER, discount INTEGER, quota INTEGER, ends TEXT);
    CREATE TABLE releases(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, config TEXT, created TEXT);
    CREATE TABLE reviews(customer TEXT, sku TEXT, stars INTEGER, body TEXT, PRIMARY KEY(customer,sku));
    """
    for sql in statements.split(";"):
        if sql.strip():
            db.execute(sql)
    db.execute("UPDATE orders SET expires=? WHERE stage='pending_payment'", (deadline(),))
    db.execute("""INSERT INTO ledger SELECT id,order_no,total_cents,'legacy',confirmed_at FROM orders
        WHERE stage IN ('paid','shipped','completed','refunded')""")
    db.execute("""INSERT INTO ledger SELECT a.id,o.order_no,-a.refund_cents,'legacy',a.updated_at
        FROM after_sales a JOIN orders o ON o.id=a.order_id WHERE a.state='refunded'""")



def event(db, number, state):
    db.execute("INSERT INTO events(order_no,event,created) VALUES(?,?,?)", (number, state, utc_now()))


def expire(filename):
    with connect(filename) as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("""SELECT * FROM orders WHERE stage='pending_payment' AND expires<=?
                                 ORDER BY expires LIMIT 200""", (utc_now(),)).fetchall():
            db.execute("UPDATE orders SET stage='cancelled' WHERE id=?", (row["id"],))
            for item in json.loads(row["items"]):
                change_stock(db, item["sku"], item["quantity"], "expired", row["order_no"])
            event(db, row["order_no"], "expired")
