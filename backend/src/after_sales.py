import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from .database import change_stock, connect, utc_now
from .migrations import event
from .payments import enqueue
from .errors import ApiError

STATE_NAMES = {
    "pending": "待审核", "awaiting_shipment": "待寄回",
    "in_transit": "待商家收货", "refunded": "已模拟退款", "rejected": "已驳回",
}


def case_view(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"], "orderNo": row["order_no"], "state": row["state"], "kind": row["kind"],
        "lines": json.loads(row["lines"] or "[]"),
        "channel": row["channel"],
        "reason": row["reason"], "note": row["note"],
        "returnAddress": row["return_address"],
        "tracking": json.loads(row["tracking"]) if row["tracking"] else None,
        "refundCents": row["refund_cents"],
        "restocked": bool(row["restocked"]) if row["restocked"] is not None else None,
        "createdAt": row["created_at"], "updatedAt": row["updated_at"],
    }


CASE_SELECT = "SELECT after_sales.*, orders.order_no, (SELECT state FROM refund_jobs WHERE reference=after_sales.id) AS channel FROM after_sales JOIN orders ON orders.id=after_sales.order_id"


def latest_case(db: sqlite3.Connection, order_id: str) -> dict | None:
    row = db.execute(
        CASE_SELECT + " WHERE order_id=? ORDER BY after_sales.rowid DESC LIMIT 1", (order_id,),
    ).fetchone()
    return case_view(row) if row else None


def remaining(db, order):
    items = json.loads(order["items"])
    available = {item["sku"]: item["quantity"] for item in items}
    for row in db.execute("SELECT lines FROM after_sales WHERE order_id=? AND state='refunded'", (order["id"],)):
        for item in json.loads(row["lines"] or order["items"]):
            available[item["sku"]] -= item["quantity"]
    return available


def allocation(db, order, quantities):
    available = remaining(db, order)
    if quantities is None:
        quantities = available.copy()
    if any(q < 0 or q > available.get(sku, -1) for sku, q in quantities.items()) or not any(quantities.values()):
        raise ApiError("请核对各商品可退数量。", 409)
    items = json.loads(order["items"])
    subtotal = sum(item["subtotalCents"] for item in items)
    net = subtotal - order["discount_cents"]
    # Allocate using cumulative cents so every rounding remainder is refunded exactly once.
    offset = 0
    lines = []
    for item in items:
        sku = item["sku"]
        count = quantities.get(sku, 0)
        if count:
            price = item["priceCents"]
            start = offset + (item["quantity"] - available[sku]) * price
            amount = (start + price * count) * net // subtotal - start * net // subtotal
            lines.append({"sku": sku, "quantity": count, "amount": amount})
        offset += item["subtotalCents"]
    return lines


class AfterSales:
    def __init__(self, filename: Path):
        self.filename = filename

    def list(self, state: str = "", offset=0) -> list[dict]:
        with connect(self.filename) as db:
            return [case_view(row) for row in db.execute(
                CASE_SELECT + " WHERE (?='' OR state=?) ORDER BY after_sales.rowid DESC LIMIT 100 OFFSET ?", (state, state, offset),
            )]

    def request(self, customer: str, number: str, kind: str, reason: str, quantities=None) -> dict:
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            order = db.execute("SELECT * FROM orders WHERE order_no=? AND customer_id=?", (number, customer)).fetchone()
            if order is None:
                raise ApiError("订单不存在。", 404)
            existing = latest_case(db, order["id"])
            if existing and existing["state"] not in {"rejected", "refunded"}:
                if existing["kind"] == kind:
                    return existing
                raise ApiError("此订单已有售后申请。", 409)
            if db.execute("SELECT 1 FROM refund_jobs WHERE order_no=? AND state<>'succeeded'", (number,)).fetchone():
                raise ApiError("上笔渠道退款尚未完成，请稍后再申请。", 409)
            valid = (kind == "cancel_paid" and order["stage"] == "paid") or (
                kind == "return" and order["stage"] in {"shipped", "completed"}
            )
            if not valid:
                raise ApiError("订单当前状态不支持此类售后申请。", 409)
            lines = allocation(db, order, quantities if kind == "return" else None)
            now = utc_now()
            db.execute(
                """INSERT INTO after_sales(id, order_id, kind, state, reason, created_at, updated_at, lines)
                VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)""",
                (str(uuid4()), order["id"], kind, reason, now, now, json.dumps(lines)),
            )
            return latest_case(db, order["id"])

    def send_tracking(self, customer: str, case_id: str, tracking: dict) -> dict:
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            case = db.execute(
                CASE_SELECT + " WHERE after_sales.id=? AND orders.customer_id=?", (case_id, customer),
            ).fetchone()
            if case is None:
                raise ApiError("售后申请不存在。", 404)
            if case["state"] == "in_transit" and case_view(case)["tracking"] == tracking:
                return case_view(case)
            if case["state"] != "awaiting_shipment":
                raise ApiError("当前售后状态不允许提交退货运单。", 409)
            self._update(db, case_id, state="in_transit", tracking=tracking)
            return self._get(db, case_id)

    def review(self, case_id: str, action: str, note: str = "", restock: bool = False,
               return_address: str = "", accepted=None) -> dict:
        with connect(self.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            case = self._get(db, case_id)
            state = case["state"]
            if action == "reject":
                if state == "rejected":
                    return case
                if state != "pending":
                    raise ApiError("只有待审核申请可以驳回。", 409)
                self._update(db, case_id, state="rejected", note=note)
            elif action == "approve" and case["kind"] == "return":
                if state in {"awaiting_shipment", "in_transit", "refunded"}:
                    return case
                if state != "pending":
                    raise ApiError("只有待审核退货可以批准。", 409)
                if len(return_address) < 5:
                    raise ApiError("请填写退货收件信息。")
                self._update(db, case_id, state="awaiting_shipment", note=note, return_address=return_address)
            else:
                cancellation = action == "approve" and case["kind"] == "cancel_paid"
                returned = action == "receive" and case["kind"] == "return"
                if state == "refunded" and (cancellation or returned):
                    return case
                if not ((cancellation and state == "pending") or (returned and state == "in_transit")):
                    raise ApiError("当前售后状态不支持此操作。", 409)
                self._refund(db, case, note, restock=cancellation or restock, accepted=accepted)
            return self._get(db, case_id)

    @staticmethod
    def _get(db: sqlite3.Connection, case_id: str) -> dict:
        row = db.execute(CASE_SELECT + " WHERE after_sales.id=?", (case_id,)).fetchone()
        if row is None:
            raise ApiError("售后申请不存在。", 404)
        return case_view(row)

    @staticmethod
    def _update(db: sqlite3.Connection, case_id: str, *, state: str, note=None, tracking=None,
                refund=None, restocked=None, return_address=None) -> None:
        db.execute(
            """UPDATE after_sales SET state=?, note=COALESCE(?, note), tracking=COALESCE(?, tracking),
            refund_cents=COALESCE(?, refund_cents), restocked=COALESCE(?, restocked),
            return_address=COALESCE(?, return_address), updated_at=? WHERE id=?""",
            (state, note, json.dumps(tracking, ensure_ascii=False) if tracking else None,
             refund, restocked, return_address, utc_now(), case_id),
        )

    def _refund(self, db: sqlite3.Connection, case: dict, note: str, *, restock: bool, accepted=None) -> None:
        order = db.execute("SELECT * FROM orders WHERE order_no=?", (case["orderNo"],)).fetchone()
        allowed = {"paid"} if case["kind"] == "cancel_paid" else {"shipped", "completed"}
        if order["stage"] not in allowed:
            raise ApiError("订单状态已变化，请刷新后核对。", 409)
        lines = case["lines"] or allocation(db, order, None)
        reason = "cancel_paid" if case["kind"] == "cancel_paid" else "return_received"
        if accepted is not None and set(accepted) != {item["sku"] for item in lines}:
            raise ApiError("请逐项确认验收数量。")
        for item in lines:
            count = accepted[item["sku"]] if accepted is not None else (item["quantity"] if restock else 0)
            if count > item["quantity"]:
                raise ApiError("可售数量超过本次退货数量。")
            item["accepted"] = count
            if count:
                change_stock(db, item["sku"], count, reason, order["order_no"], case["id"])
        restock = any(item["accepted"] for item in lines)
        db.execute("UPDATE after_sales SET lines=? WHERE id=?", (json.dumps(lines), case["id"]))
        last = sum(remaining(db, order).values()) == sum(item["quantity"] for item in lines)
        amount = sum(item["amount"] for item in lines)
        if last:
            amount += order["shipping_cents"]
            db.execute("UPDATE orders SET stage='refunded' WHERE id=?", (order["id"],))
        if amount and db.execute("SELECT 1 FROM payments WHERE order_no=? AND state='paid'", (order["order_no"],)).fetchone():
            enqueue(db, case["id"], order["order_no"], amount)
        else:
            db.execute("INSERT INTO ledger VALUES(?,?,?,?,?)", (case["id"], order["order_no"], -amount, "demo", utc_now()))
        event(db, order["order_no"], "refunded" if last else "partial")
        self._update(db, case["id"], state="refunded", note=note or None, refund=amount, restocked=restock)
