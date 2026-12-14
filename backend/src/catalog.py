import sqlite3
from pathlib import Path

from .database import connect, record_stock
from .errors import ApiError


def product(row: sqlite3.Row) -> dict:
    return {
        "sku": row["sku"], "name": row["name"], "category": row["category"],
        "description": row["description"], "priceCents": row["price_cents"],
        "stock": row["stock"], "active": bool(row["active"]), "imageUrl": row["image_url"],
    }


class Catalog:
    def __init__(self, filename: Path):
        self.filename = filename

    def list(self, *, include_inactive: bool = False) -> list[dict]:
        with connect(self.filename) as db:
            sql = "SELECT * FROM products"
            if not include_inactive:
                sql += " WHERE active = 1"
            return [product(row) for row in db.execute(sql + " ORDER BY sku")]

    def save(self, sku: str, fields: dict, *, create: bool = False) -> dict:
        data = [fields[key] for key in ("name", "category", "description", "priceCents", "stock", "active", "imageUrl")]
        with connect(self.filename) as db:
            if create:
                row = db.execute(
                    """INSERT INTO products(name, category, description, price_cents, stock, active, image_url, sku)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(sku) DO NOTHING RETURNING *""",
                    (*data, sku),
                ).fetchone()
                if row is None:
                    raise ApiError("商品编号已存在。", 409)
            else:
                row = db.execute(
                    """UPDATE products SET name=?, category=?, description=?, price_cents=?, stock=?, active=?, image_url=?
                    WHERE sku=? AND stock=? RETURNING *""",
                    (*data, sku, fields["expectedStock"]),
                ).fetchone()
                if row is None:
                    if db.execute("SELECT 1 FROM products WHERE sku=?", (sku,)).fetchone():
                        raise ApiError("库存已变化，请刷新商品后再保存。", 409)
                    raise ApiError("商品不存在。", 404)
            old_stock = 0 if create else fields["expectedStock"]
            record_stock(db, sku, row["stock"] - old_stock, row["stock"], "initial" if create else "adjustment")
            return product(row)

    def movements(self, sku: str, before: int | None = None) -> dict:
        with connect(self.filename) as db:
            rows = db.execute(
                """SELECT stock_movements.*, products.name FROM stock_movements JOIN products USING(sku)
                WHERE (? = '' OR sku = ?) AND (? IS NULL OR id < ?) ORDER BY id DESC LIMIT 41""",
                (sku, sku, before, before),
            ).fetchall()
        items = [
            {"id": row["id"], "sku": row["sku"], "name": row["name"], "delta": row["delta"],
             "beforeStock": row["balance"] - row["delta"], "afterStock": row["balance"],
             "reason": row["reason"], "orderNo": row["order_no"], "caseId": row["case_id"], "createdAt": row["created_at"]}
            for row in rows[:40]
        ]
        return {"items": items, "nextBefore": items[-1]["id"] if len(rows) > 40 else None}
