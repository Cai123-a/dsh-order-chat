import sqlite3
from pathlib import Path

from .database import connect, record_stock
from .ontology.model import check_action
from .errors import ApiError


def product(row: sqlite3.Row) -> dict:
    return {
        "family": row["family"], "variant": row["variant"],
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
        data = [fields[key] for key in ("name", "category", "description", "priceCents", "stock", "active", "imageUrl", "family", "variant")]
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            if create:
                row = db.execute(
                    """INSERT INTO products(name, category, description, price_cents, stock, active, image_url, family, variant, sku)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(sku) DO NOTHING RETURNING *""",
                    (*data, sku),
                ).fetchone()
                if row is None:
                    raise ApiError("商品编号已存在。", 409)
            else:
                row = db.execute(
                    """UPDATE products SET name=?, category=?, description=?, price_cents=?, stock=?, active=?, image_url=?, family=?, variant=?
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

    def adjust(self, sku, action, expected, value, version):
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            rules = check_action(db, action, version)
            if action == "stock":
                if not 0 <= value <= 100000 or abs(value-expected) > rules.maxAdjustment:
                    raise ApiError("库存调整超过允许范围。")
                sql = "UPDATE products SET stock=? WHERE sku=? AND stock=? RETURNING *"
            else:
                if value < 1 or value*100 < expected*(100-rules.maxDiscount):
                    raise ApiError("价格低于允许范围。")
                sql = "UPDATE products SET price_cents=? WHERE sku=? AND price_cents=? RETURNING *"
            row = db.execute(sql, (value,sku,expected)).fetchone()
            if not row:
                raise ApiError("商品不存在或数值已变动，请重新查询。",409)
            if action == "stock":
                record_stock(db, sku, value-expected, value, "adjustment")
            return product(row)

    def movements(self, sku: str, before: int | None = None) -> dict:
        with connect(self.filename) as db:
            rows = db.execute(
                """SELECT stock_movements.*, products.name FROM stock_movements JOIN products USING(sku)
                WHERE (? = '' OR sku = ?) AND (CAST(? AS BIGINT) IS NULL OR id < ?) ORDER BY id DESC LIMIT 41""",
                (sku, sku, before, before),
            ).fetchall()
        items = [
            {"id": row["id"], "sku": row["sku"], "name": row["name"], "delta": row["delta"],
             "beforeStock": row["balance"] - row["delta"], "afterStock": row["balance"],
             "reason": row["reason"], "orderNo": row["order_no"], "caseId": row["case_id"], "createdAt": row["created_at"]}
            for row in rows[:40]
        ]
        return {"items": items, "nextBefore": items[-1]["id"] if len(rows) > 40 else None}
