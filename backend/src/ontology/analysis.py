import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import Field

from .model import StrictModel, current
from .query import pseudonym, records
from ..database import utc_now
from ..errors import ApiError


class Report(StrictModel):
    topic: Literal["sales", "inventory", "marketing", "returns", "impact", "crossSell"]
    sku: str = Field(default="", max_length=20)
    target: str = Field(default="", max_length=20)
    percent: int = Field(default=10, ge=1, le=95)


def cutoff(days):
    return (
        (datetime.now(timezone.utc) - timedelta(days=days))
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def analyze(db, request):
    version, model = current(db)
    rules = model.rules
    topic = request.topic
    sku = request.sku.upper()
    target = request.target.upper()
    products = {p["sku"]: p for p in db.execute("SELECT * FROM products ORDER BY sku")}
    if topic in ("impact", "crossSell") and sku not in products:
        raise ApiError("请选择现有 SKU。")
    if topic == "crossSell" and (target not in products or target == sku):
        raise ApiError("请选择另一款推荐商品。")
    if topic == "impact":
        price = products[sku]["price_cents"]
        new_price = max(1, price * (100 - request.percent) // 100)
        impact = []
        for cart in db.execute("SELECT customer_id,quantity FROM cart_items WHERE sku=?", (sku,)):
            total = db.execute(
                """SELECT sum(quantity*price_cents) AS n FROM cart_items JOIN products USING(sku)
                                  WHERE customer_id=?""",
                (cart["customer_id"],),
            ).fetchone()["n"]
            reduced = total - (price - new_price) * cart["quantity"]
            impact.append((total, reduced))
        rows = []
        for coupon in records(db, "Coupon", None):
            if coupon["ends"] and coupon["ends"] <= utc_now():
                continue
            rows.append(
                {
                    "优惠码": coupon["id"],
                    "门槛（分）": coupon["minimum"],
                    "跌破门槛购物车": sum(b < coupon["minimum"] <= a for a, b in impact),
                }
            )
        drafts = sum(
            any(i["sku"] == sku for i in json.loads(r["items"]))
            for r in db.execute("SELECT items FROM orders WHERE confirmed_at IS NULL")
        )
        summary = f"{sku} 从 {price} 分降至 {new_price} 分，涉及 {len(impact)} 个购物车、{drafts} 份草稿。已提交订单保留成交价。"
        return {"version": version, "summary": summary, "rows": rows}

    week, fortnight, month = cutoff(7), cutoff(14), cutoff(30)
    sales = [Counter(), Counter()]
    volume, returned = Counter(), Counter()
    spend, last = Counter(), {}
    purchases = defaultdict(set)
    reasons = defaultdict(Counter)
    cases = defaultdict(list)
    for case in db.execute(
        """SELECT a.* FROM after_sales a JOIN orders o ON o.id=a.order_id
                          WHERE a.state='refunded' AND o.confirmed_at>=?""",
        (cutoff(90),),
    ):
        cases[case["order_id"]].append(case)
    orders = db.execute(
        """SELECT * FROM orders WHERE stage IN ('paid','shipped','completed','refunded')
                         AND confirmed_at>=?""",
        (cutoff(90),),
    )
    for order in orders:
        date = order["confirmed_at"]
        uid = order["customer_id"]
        items = json.loads(order["items"])
        refunds = cases[order["id"]]
        net = order["total_cents"] - sum(r["refund_cents"] for r in refunds)
        if uid and uid.startswith("user-") and net > 0:
            spend[uid] += net
            last[uid] = max(date, last.get(uid, ""))
        if date < month:
            continue
        reversed_qty = Counter()
        for case in refunds:
            for line in json.loads(case["lines"] or order["items"]):
                code = line["sku"]
                reversed_qty[code] += line["quantity"]
                reason = next(
                    (
                        label
                        for label in ("质量", "尺寸", "物流", "破损", "重复", "不合适")
                        if label in case["reason"]
                    ),
                    "其他",
                )
                reasons[code][reason] += line["quantity"]
        for item in items:
            code = item["sku"]
            quantity = item["quantity"]
            kept = quantity - reversed_qty[code]
            volume[code] += quantity
            returned[code] += reversed_qty[code]
            if uid and uid.startswith("user-") and kept:
                purchases[uid].add(code)
            if date >= fortnight:
                sales[0 if date >= week else 1][code] += item["subtotalCents"]
    rows = []
    if topic == "sales":
        summary = (
            "近 7 天与前 7 天按下单时间比较，单位为分。统计已付款商品原价金额，含后续退款，未扣优惠和运费。"
        )
        for code in sales[0].keys() | sales[1].keys():
            rows.append(
                {
                    "SKU": code,
                    "近7天": sales[0][code],
                    "前7天": sales[1][code],
                    "变化": sales[0][code] - sales[1][code],
                }
            )
        rows.sort(key=lambda row: (row["变化"], row["SKU"]))
    elif topic == "inventory":
        summary = f"近 30 天净销量按日均折算，建议补货量覆盖未来 {rules.horizon} 天。"
        for code, p in products.items():
            units = volume[code] - returned[code]
            rows.append(
                {
                    "SKU": code,
                    "商品": p["name"],
                    "可售": p["stock"],
                    "净销量": units,
                    "可售天数": round(p["stock"] * 30 / units, 1) if units else "无销量",
                    "建议补货": (
                        max(0, math.ceil(units * rules.horizon / 30) - p["stock"]) if p["active"] else 0
                    ),
                }
            )
        rows.sort(key=lambda row: -row["建议补货"])
    elif topic == "returns":
        summary = "近 30 天付款订单按件统计，含批准取消与已验收退货，原因按关键词归类。"
        for code in volume:
            rows.append(
                {
                    "SKU": code,
                    "售出": volume[code],
                    "退回": returned[code],
                    "退款率%": round(100 * returned[code] / volume[code], 2),
                    "主要原因": "、".join(f"{k} {n}" for k, n in reasons[code].most_common(3)),
                }
            )
        rows.sort(key=lambda row: -row["退款率%"])
    elif topic == "marketing":
        quiet = cutoff(rules.inactiveDays)
        rows = [
            {"会员代号": pseudonym(uid), "净消费（分）": amount, "最近购买": last[uid]}
            for uid, amount in spend.most_common()
            if amount >= rules.spendCents and last[uid] < quiet
        ]
        summary = f"近 90 天净消费至少 {rules.spendCents} 分、近 {rules.inactiveDays} 天未购买的会员。建议创建限量回访券，人工审核后发放。"
    else:
        rows = [
            {"会员代号": pseudonym(uid), "已购": sku, "推荐": target}
            for uid, codes in purchases.items()
            if sku in codes and target not in codes
        ]
        summary = (
            f"近 30 天买过 {sku} 且同期未买 {target} 的会员。推荐商品可售 {products[target]['stock']} 件。"
        )
    return {
        "summary": summary + f" 共 {len(rows)} 条，最多展示 100 条。",
        "rows": rows[:100],
        "version": version,
    }


def interpret(question):
    code = re.findall(r"(?<![A-Za-z0-9])[A-Za-z0-9]+-[A-Za-z0-9-]+", question)
    for keyword, topic in [
        ("降价|调价", "impact"),
        ("未买|没买|搭配|交叉", "crossSell"),
        ("退货|退款|售后", "returns"),
        ("库存|缺货|补货", "inventory"),
        ("会员|召回|营销", "marketing"),
        ("销售|销量|营收", "sales"),
    ]:
        if re.search(keyword, question):
            percent = re.search(r"(\d+)[%％]", question)
            if percent and (len(percent[1]) > 2 or not 1 <= int(percent[1]) <= 95):
                raise ApiError("请输入 1 至 95 的整数降幅。")
            return Report(
                topic=topic,
                sku=code[0] if code else "",
                target=code[1] if len(code) > 1 else "",
                percent=int(percent[1]) if percent else 10,
            )
    raise ApiError("演示模式支持销售、库存、退款、会员召回、交叉推荐与降价分析。")
