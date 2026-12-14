import json
from collections import Counter
from hashlib import sha256

from pydantic import Field

from .model import Key, StrictModel, current
from ..errors import ApiError


class Query(StrictModel):
    object: Key
    field: Key = "id"
    value: str = Field(default="", max_length=128)
    path: list[Key] = Field(default_factory=list, max_length=4)
    offset: int = Field(default=0, ge=0, le=1000000)
    limit: int = Field(default=25, ge=1, le=100)


def pseudonym(uid):
    return sha256(uid.encode()).hexdigest()[:20] if uid else None


def order_rows(db, customer):
    sql = "SELECT * FROM orders WHERE confirmed_at IS NOT NULL"
    args = ()
    if customer is not None:
        sql += " AND customer_id=?"
        args = (customer,)
    return db.execute(sql + " ORDER BY confirmed_at DESC,id", args)


def records(db, source, customer):
    if source in {"Product", "SKU", "Inventory"}:
        reserved = Counter()
        if source == "Inventory" and customer is None:
            for row in db.execute("SELECT items FROM orders WHERE stage='pending_payment'"):
                for item in json.loads(row["items"]):
                    reserved[item["sku"]] += item["quantity"]
        seen = set()
        for p in db.execute("SELECT * FROM products ORDER BY sku"):
            if customer is not None and not p["active"]:
                continue
            sku = p["sku"]
            family = "family-" + p["family"] if p["family"] else sku
            if source == "SKU":
                yield dict(
                    id=sku,
                    product=family,
                    name=p["name"],
                    variant=p["variant"],
                    priceCents=p["price_cents"],
                    active=bool(p["active"]),
                )
            elif source == "Inventory":
                yield dict(id=sku, warehouse="MAIN", available=p["stock"], reserved=reserved[sku])
            elif family not in seen:
                seen.add(family)
                yield dict(id=family, name=p["family"] or p["name"], category=p["category"])
    elif source == "Warehouse":
        yield dict(id="MAIN", name="默认仓")
    elif source == "Customer":
        for row in db.execute(
            """SELECT id FROM members UNION SELECT customer_id FROM orders
                                 WHERE customer_id IS NOT NULL AND confirmed_at IS NOT NULL ORDER BY id"""
        ):
            yield dict(id=pseudonym(row["id"]), kind="会员" if row["id"].startswith("user-") else "访客")
    elif source == "Ticket":
        for row in db.execute("SELECT id, customer, answer, created FROM tickets ORDER BY id DESC"):
            yield dict(
                id=str(row["id"]),
                customer=pseudonym(row["customer"]),
                state="已回复" if row["answer"] else "待回复",
                created=row["created"],
            )
    elif source == "Coupon":
        yield dict(id="WELCOME10", minimum=10000, discount=1000, quota=None, ends=None)
        for row in db.execute("SELECT * FROM coupons ORDER BY code"):
            yield dict(
                id=row["code"],
                minimum=row["minimum"],
                discount=row["discount"],
                quota=row["quota"],
                ends=row["ends"],
            )
    elif source == "Payment":
        for row in db.execute("SELECT * FROM ledger ORDER BY created DESC,reference"):
            yield dict(
                id=row["reference"],
                order=row["order_no"],
                amountCents=row["amount"],
                channel=row["source"],
                created=row["created"],
            )
    elif source == "AfterSale":
        sql = "SELECT a.*,o.order_no FROM after_sales a JOIN orders o ON a.order_id=o.id"
        if customer is not None:
            sql += " WHERE o.customer_id=?"
        for row in db.execute(
            sql + " ORDER BY a.created_at DESC,a.id", () if customer is None else (customer,)
        ):
            yield dict(
                id=row["id"],
                order=row["order_no"],
                kind=row["kind"],
                state=row["state"],
                refundCents=row["refund_cents"],
            )
    else:
        for row in order_rows(db, customer):
            number = row["order_no"]
            if source == "Order":
                yield dict(
                    id=number,
                    customer=pseudonym(row["customer_id"]),
                    status=row["stage"] or "confirmed",
                    totalCents=row["total_cents"],
                    coupon=row["coupon"],
                    created=row["confirmed_at"],
                )
            elif source == "Shipment" and row["tracking"]:
                tracking = json.loads(row["tracking"])
                yield dict(id=number, order=number, carrier=tracking["carrier"], number=tracking["number"])
            elif source == "OrderItem":
                for item in json.loads(row["items"]):
                    yield dict(
                        id=number + "-" + item["sku"],
                        order=number,
                        sku=item["sku"],
                        quantity=item["quantity"],
                        subtotalCents=item["subtotalCents"],
                    )


PUBLIC = {"Product", "SKU", "Inventory", "Order", "OrderItem", "Shipment", "AfterSale"}


def query(db, request, *, customer, model=None):
    model = model or current(db)[1]
    key = request.object
    fields = {}
    for name in [key, *request.path]:
        obj = model.objects.get(name)
        if not obj or (customer is not None and obj.source not in PUBLIC):
            raise ApiError("对象不可用。", 403)
        fields[name] = dict(obj.fields)
        if customer is not None:
            for private in ("customer", "reserved", "warehouse", "coupon"):
                fields[name].pop(private, None)
    if request.field not in fields[key]:
        raise ApiError("筛选字段不可用。")
    rows = records(db, model.objects[key].source, customer)
    if request.value:
        rows = (row for row in rows if str(row[request.field]) == request.value)
    for target in request.path:
        link = next((r for r in model.links if {r.start, r.end} == {key, target}), None)
        if not link:
            raise ApiError("对象之间没有已发布的关系。")
        left, right = (link.left, link.right) if key == link.start else (link.right, link.left)
        if left not in fields[key] or right not in fields[target]:
            raise ApiError("无法访问该关系。", 403)
        values = {row[left] for row in rows if row[left] not in (None, "")}
        rows = matching(db, model.objects[target].source, customer, right, values)
        key = target
    items = []
    count = 0
    for row in rows:
        if request.offset <= count < request.offset + request.limit:
            items.append({k: row[k] for k in fields[key]})
        count += 1
    return {"object": key, "fields": fields[key], "items": items, "total": count}


def matching(db, source, customer, field, values):
    if values:
        for row in records(db, source, customer):
            if row[field] in values:
                yield row
