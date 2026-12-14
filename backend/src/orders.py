import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError

from .database import connect

CATALOG = (
    {"sku": "KB-01", "name": "机械键盘", "priceCents": 29900},
    {"sku": "MS-01", "name": "无线鼠标", "priceCents": 8900},
    {"sku": "ST-01", "name": "桌面支架", "priceCents": 12900},
    {"sku": "HD-01", "name": "降噪耳机", "priceCents": 45900},
)
PRODUCTS = {product["sku"]: product for product in CATALOG}


class OrderError(ValueError):
    pass


class OrderItem(BaseModel):
    sku: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=99)]


OrderItems = Annotated[list[OrderItem], Field(min_length=1, max_length=len(CATALOG))]
ITEMS_ADAPTER = TypeAdapter(OrderItems)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _order(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "orderNo": row["order_no"],
        "items": json.loads(row["items"]),
        "totalCents": row["total_cents"],
        "status": "confirmed" if row["confirmed_at"] else "draft",
        "createdAt": row["created_at"],
        "confirmedAt": row["confirmed_at"],
    }


class Orders:
    def __init__(self, filename: Path):
        self.filename = filename

    def create_draft(self, draft_id: str, items: list) -> dict:
        try:
            items = ITEMS_ADAPTER.validate_python(items)
        except ValidationError as error:
            raise OrderError("请选择目录中的商品，每项数量须为 1–99 的整数。") from error
        quantities: dict[str, int] = {}
        for item in items:
            quantity = quantities.get(item.sku, 0) + item.quantity
            if quantity > 99:
                raise OrderError("每种商品最多购买 99 件。")
            quantities[item.sku] = quantity
        lines = []
        for sku, quantity in quantities.items():
            product = PRODUCTS.get(sku)
            if product is None:
                raise OrderError(f"目录中没有商品 {sku}。")
            lines.append({**product, "quantity": quantity, "subtotalCents": product["priceCents"] * quantity})
        total = sum(line["subtotalCents"] for line in lines)
        order_no = "ORD-" + draft_id.replace("-", "")[:12].upper()
        with connect(self.filename) as db:
            db.execute(
                """
                INSERT INTO orders(id, order_no, items, total_cents, created_at)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING
                """,
                (draft_id, order_no, json.dumps(lines, ensure_ascii=False), total, utc_now()),
            )
            return _order(db.execute("SELECT * FROM orders WHERE id = ?", (draft_id,)).fetchone())

    def draft(self, draft_id: str) -> dict | None:
        with connect(self.filename) as db:
            return _order(db.execute(
                "SELECT * FROM orders WHERE id = ? AND confirmed_at IS NULL", (draft_id,)
            ).fetchone())

    def confirm(self, draft_id: str) -> dict | None:
        with connect(self.filename) as db:
            db.execute(
                "UPDATE orders SET confirmed_at = ? WHERE id = ? AND confirmed_at IS NULL",
                (utc_now(), draft_id),
            )
            return _order(db.execute("SELECT * FROM orders WHERE id = ?", (draft_id,)).fetchone())

    def get(self, order_no: str) -> dict | None:
        with connect(self.filename) as db:
            return _order(db.execute(
                "SELECT * FROM orders WHERE order_no = ? AND confirmed_at IS NOT NULL",
                (order_no.strip().upper(),),
            ).fetchone())

    def recent(self, limit: int = 10) -> list[dict]:
        with connect(self.filename) as db:
            rows = db.execute(
                """
                SELECT * FROM orders WHERE confirmed_at IS NOT NULL
                ORDER BY confirmed_at DESC, rowid DESC LIMIT ?
                """,
                (limit,),
            )
            return [_order(row) for row in rows]
