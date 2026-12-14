import json
import sqlite3
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError

from .after_sales import latest_case, remaining
from .database import change_stock, connect, utc_now
from .ontology.model import check_action
from .migrations import deadline, event, expire
from .errors import ApiError


class OrderError(ValueError):
    pass


class OrderItem(BaseModel):
    sku: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=99)]


MAX_ORDER_LINES = 40
OrderItems = Annotated[list[OrderItem], Field(min_length=1, max_length=MAX_ORDER_LINES)]
ITEMS_ADAPTER = TypeAdapter(OrderItems)
STAGES = {
    "pending_payment": "待付款", "paid": "待发货", "shipped": "待收货",
    "completed": "已完成", "cancelled": "已取消", "refunding": "退款处理中", "refunded": "已退款", "confirmed": "旧版订单",
}


def _order(row: sqlite3.Row | None, db: sqlite3.Connection | None = None) -> dict | None:
    if row is None:
        return None
    status = row["stage"] or ("confirmed" if row["confirmed_at"] else "draft")
    if db and status == "refunded" and db.execute(
        "SELECT 1 FROM refund_jobs WHERE order_no=? AND state<>'succeeded'", (row["order_no"],)
    ).fetchone():
        status = "refunding"
    return {
        "id": row["id"],
        "orderNo": row["order_no"],
        "items": json.loads(row["items"]),
        "totalCents": row["total_cents"],
        "status": status,
        "expiresAt": row["expires"] if row["stage"] == "pending_payment" else None,
        "events": [dict(r) for r in db.execute("SELECT event,created FROM events WHERE order_no=? ORDER BY id", (row["order_no"],))] if db else [],
        "createdAt": row["created_at"],
        "confirmedAt": row["confirmed_at"],
        "shippingCents": row["shipping_cents"],
        "discountCents": row["discount_cents"],
        "delivery": json.loads(row["delivery"]) if row["delivery"] else None,
        "tracking": json.loads(row["tracking"]) if row["tracking"] else None,
        "remaining": remaining(db, row) if db and row["stage"] in {"shipped", "completed"} else {},
        "afterSale": latest_case(db, row["id"]) if db is not None else None,
    }


def public_order(order: dict | None) -> dict | None:
    if order is None:
        return None
    public = {key: value for key, value in order.items() if key not in {"delivery", "afterSale"}}
    case = order.get("afterSale")
    public["afterSale"] = {key: case[key] for key in ("kind", "state", "refundCents", "channel")} if case else None
    return public


def _lines(db: sqlite3.Connection, items: list) -> list[dict]:
    try:
        items = ITEMS_ADAPTER.validate_python(items)
    except ValidationError as error:
        raise OrderError("请选择商品，每项数量须为 1–99 的整数。") from error
    quantities: dict[str, int] = {}
    for item in items:
        quantity = quantities.get(item.sku, 0) + item.quantity
        if quantity > 99:
            raise OrderError("每种商品最多购买 99 件。")
        quantities[item.sku] = quantity
    lines = []
    for sku, quantity in sorted(quantities.items()):
        product = db.execute("SELECT * FROM products WHERE sku=? AND active=1", (sku,)).fetchone()
        if product is None:
            raise OrderError(f"商品 {sku} 不存在或已下架。")
        if product["stock"] < quantity:
            raise OrderError(f"{product['name']}库存不足，剩余 {product['stock']} 件。")
        price = product["price_cents"]
        lines.append({"sku": sku, "name": " ".join(filter(None, (product["name"], product["variant"]))), "quantity": quantity,
                      "priceCents": price, "subtotalCents": price * quantity})
    return lines


def quote(lines: list[dict], coupon: str, db=None) -> dict:
    subtotal = sum(line["subtotalCents"] for line in lines)
    shipping = 1000 if 0 < subtotal < 29900 else 0
    discount = 0
    if coupon == "WELCOME10" and subtotal >= 10000:
        discount = 1000
    elif coupon:
        rule = db.execute("""SELECT * FROM coupons WHERE code=? AND minimum<=? AND ends>?
            AND quota>(SELECT count(*) FROM orders WHERE coupon=? AND stage<>'cancelled')""",
                          (coupon, subtotal, utc_now(), coupon)).fetchone()
        if not rule:
            raise ApiError("优惠码无效、已用完或未达到使用门槛。")
        discount = rule["discount"]
    key = sha256(json.dumps([lines, coupon, discount, shipping], sort_keys=True).encode()).hexdigest()
    return {"items": lines, "subtotalCents": subtotal, "shippingCents": shipping,
            "discountCents": discount, "totalCents": subtotal + shipping - discount, "version": key}


class Orders:
    def __init__(self, filename: Path, customer_id: str | None = None):
        self.filename = filename
        self.customer_id = customer_id

    def create_draft(self, draft_id: str, items: list) -> dict:
        order_no = "ORD-" + draft_id.replace("-", "")[:12].upper()
        with connect(self.filename) as db:
            lines = _lines(db, items)
            total = quote(lines, "")["subtotalCents"]
            db.execute(
                """
                INSERT INTO orders(id, order_no, items, total_cents, created_at, customer_id)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING
                """,
                (draft_id, order_no, json.dumps(lines, ensure_ascii=False), total, utc_now(), self.customer_id),
            )
            return _order(db.execute("SELECT * FROM orders WHERE id = ?", (draft_id,)).fetchone())

    def draft(self, draft_id: str) -> dict | None:
        with connect(self.filename) as db:
            return _order(db.execute(
                "SELECT * FROM orders WHERE id = ? AND confirmed_at IS NULL AND customer_id IS ?",
                (draft_id, self.customer_id),
            ).fetchone())

    def preview(self, coupon: str = "", draft_id: str | None = None) -> dict:
        with connect(self.filename) as db:
            items = self._checkout_items(db, draft_id)
            return quote(_lines(db, items) if items else [], coupon, db)

    def _checkout_items(self, db: sqlite3.Connection, draft_id: str | None) -> list:
        if draft_id is None:
            return [dict(row) for row in db.execute(
                "SELECT sku, quantity FROM cart_items WHERE customer_id=? ORDER BY sku", (self.customer_id,),
            )]
        existing = db.execute(
            "SELECT * FROM orders WHERE id=? AND customer_id IS ?", (draft_id, self.customer_id),
        ).fetchone()
        if existing is None or existing["confirmed_at"]:
            raise ApiError("订单草稿不存在或已提交。", 404)
        return json.loads(existing["items"])

    def submit(self, key: str, expected: str, delivery: dict, coupon: str, draft_id: str | None = None) -> dict:
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM orders WHERE customer_id=? AND checkout_key=?", (self.customer_id, key),
            ).fetchone()
            if existing is not None:
                if draft_id and existing["id"] != draft_id:
                    raise ApiError("结算请求已用于另一笔订单。", 409)
                return _order(existing, db)
            items = self._checkout_items(db, draft_id)
            if not items:
                raise ApiError("购物车为空。", 409)
            result = quote(_lines(db, items), coupon, db)
            if result["version"] != expected:
                raise ApiError("商品价格或数量有变化，请核对最新结算金额。", 409)
            now = utc_now()
            identifier = draft_id or str(uuid4())
            number = "ORD-" + identifier.replace("-", "")[:12].upper()
            for item in result["items"]:
                change_stock(db, item["sku"], -item["quantity"], "checkout", number)
            values = (
                json.dumps(result["items"], ensure_ascii=False), result["totalCents"],
                now, self.customer_id, key, json.dumps(delivery, ensure_ascii=False),
                result["shippingCents"], result["discountCents"],
            )
            if draft_id:
                row = db.execute(
                    """UPDATE orders SET items=?, total_cents=?, confirmed_at=?, customer_id=?, checkout_key=?,
                    delivery=?, shipping_cents=?, discount_cents=?, stage='pending_payment' WHERE id=? RETURNING *""",
                    (*values, identifier),
                ).fetchone()
            else:
                row = db.execute(
                    """INSERT INTO orders(items, total_cents, confirmed_at, customer_id, checkout_key, delivery,
                    shipping_cents, discount_cents, id, order_no, created_at, stage)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_payment') RETURNING *""",
                    (*values, identifier, number, now),
                ).fetchone()
                db.execute("DELETE FROM cart_items WHERE customer_id=?", (self.customer_id,))
            row = db.execute("UPDATE orders SET expires=?,coupon=? WHERE id=? RETURNING *",
                             (deadline(), coupon, identifier)).fetchone()
            event(db, number, "pending_payment")
            return _order(row, db)

    def get(self, order_no: str) -> dict | None:
        with connect(self.filename) as db:
            return _order(db.execute(
                """SELECT * FROM orders WHERE order_no = ? AND confirmed_at IS NOT NULL
                AND (customer_id IS ? OR (customer_id IS NULL AND stage IS NULL AND delivery IS NULL))""",
                (order_no.strip().upper(), self.customer_id),
            ).fetchone(), db)

    def recent(self, limit: int = 50, *, admin: bool = False, search="", stage="", offset=0) -> list[dict]:
        with connect(self.filename) as db:
            sql = "SELECT * FROM orders WHERE confirmed_at IS NOT NULL"
            args = []
            if not admin:
                sql += " AND customer_id IS ?"
                args.append(self.customer_id)
            if search:
                sql += " AND instr(order_no,?)>0"
                args.append(search.upper())
            if stage == "confirmed":
                sql += " AND stage IS NULL"
            elif stage in {"refunding", "refunded"}:
                sql += " AND stage='refunded' AND "
                if stage == "refunded":
                    sql += "NOT "
                sql += "EXISTS (SELECT 1 FROM refund_jobs WHERE order_no=orders.order_no AND state<>'succeeded')"
            elif stage:
                sql += " AND stage=?"
                args.append(stage)
            rows = db.execute(sql + " ORDER BY confirmed_at DESC, rowid DESC LIMIT ? OFFSET ?", (*args, limit, offset))
            return [_order(row, db) for row in rows]

    def transition(self, order_no: str, action: str, tracking: dict | None = None, *, version=None) -> dict:
        if action == "pay":
            expire(self.filename)
        previous, stage = {
            "pay": ("pending_payment", "paid"), "cancel": ("pending_payment", "cancelled"),
            "ship": ("paid", "shipped"), "receive": ("shipped", "completed"),
        }[action]
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            if version is not None:
                check_action(db, action, version)
            row = db.execute("SELECT * FROM orders WHERE order_no=? AND confirmed_at IS NOT NULL", (order_no,)).fetchone()
            if row is None or (action != "ship" and row["customer_id"] != self.customer_id):
                raise ApiError("订单不存在。", 404)
            if row["stage"] == stage:
                return _order(row, db)
            if row["stage"] != previous:
                raise ApiError("订单当前状态不支持此操作。", 409)
            if action == "ship" and db.execute(
                "SELECT 1 FROM after_sales WHERE order_id=? AND kind='cancel_paid' AND state='pending'", (row["id"],),
            ).fetchone():
                raise ApiError("该订单有待审核的取消申请，请先处理售后。", 409)
            if action == "pay":
                if db.execute("SELECT 1 FROM payments WHERE order_no=?", (order_no,)).fetchone():
                    raise ApiError("请使用原测试渠道完成付款。", 409)
                if row["expires"] and row["expires"] <= utc_now():
                    raise ApiError("付款已超时。", 409)
                db.execute("INSERT INTO ledger VALUES(?,?,?,?,?)",
                           (row["id"], order_no, row["total_cents"], "demo", utc_now()))
            event(db, order_no, stage)
            if action == "cancel":
                for item in json.loads(row["items"]):
                    change_stock(db, item["sku"], item["quantity"], "cancel_unpaid", row["order_no"])
            row = db.execute(
                "UPDATE orders SET stage=?, tracking=COALESCE(?, tracking) WHERE id=? RETURNING *",
                (stage, json.dumps(tracking, ensure_ascii=False) if tracking else None, row["id"]),
            ).fetchone()
            return _order(row, db)
