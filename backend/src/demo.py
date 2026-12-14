import re

from .orders import CATALOG, OrderError, Orders

ALIASES = {
    "KB-01": "机械键盘|键盘",
    "MS-01": "无线鼠标|鼠标",
    "ST-01": "桌面支架|支架",
    "HD-01": "降噪耳机|耳机",
}
NUMERALS = "零一二三四五六七八九"
ORDER_NUMBER = re.compile(r"(?<![A-Za-z0-9_])ORD-[A-F0-9]{12}(?![A-Za-z0-9_])", re.IGNORECASE)


def _money(cents: int) -> str:
    return f"¥{cents // 100}.{cents % 100:02}"


def _quantity(text: str) -> int:
    if text.isascii() and text.isdigit():
        return int(text)
    text = text.replace("两", "二")
    if "十" not in text:
        return NUMERALS.find(text)
    tens, _, ones = text.partition("十")
    if (tens and tens not in NUMERALS) or (ones and ones not in NUMERALS):
        return 0
    return (NUMERALS.index(tens) if tens else 1) * 10 + (NUMERALS.index(ones) if ones else 0)


def demo_reply(message: str, history: list[dict], turn_id: str, orders: Orders) -> str:
    order_no = ORDER_NUMBER.search(message)
    if order_no:
        order = orders.get(order_no[0])
        if order is None:
            return "没找到这笔已确认的订单，请核对订单号。"
        items = "、".join(f"{item['name']} × {item['quantity']}" for item in order["items"])
        return f"订单 {order['orderNo']} 已确认。商品：{items}，合计 {_money(order['totalCents'])}。"
    if "订单" in message and re.search("查询|查看|最近|列出|我的|有哪些|查一下", message):
        recent = orders.recent(5)
        if not recent:
            return "目前还没有已确认的订单。可以先试试「帮我下单 2 个无线鼠标」。"
        return "\n".join(["最近的订单", *[
            f"{order['orderNo']} · {_money(order['totalCents'])} · 已确认" for order in recent
        ]])
    if re.search("目录|商品|多少钱|价格|有什么", message) and not re.search("下单|购买|帮我买|创建订单", message):
        return "\n".join(["当前商品目录", *[
            f"{item['name']}（{item['sku']}） · {_money(item['priceCents'])}" for item in CATALOG
        ]])
    previous = history[-1] if history else {}
    is_followup = previous.get("role") == "assistant" and "请告诉我商品名称" in previous["content"]
    if re.search("下单|想买|购买|帮我买|来一|创建订单", message) or is_followup:
        number = r"([0-9]+|[一二两三四五六七八九十]{1,3})"
        unit = "[件个把台副套只]?"
        items = []
        for sku, aliases in ALIASES.items():
            name = f"(?:{aliases}|{sku})"
            before = re.search(rf"{number}\s*{unit}\s*{name}", message, re.IGNORECASE)
            after = re.search(rf"{name}\s*(?:[×x*]\s*)?{number}\s*{unit}(?!-)", message, re.IGNORECASE)
            quantity = before or after
            if quantity or re.search(name, message, re.IGNORECASE):
                items.append({"sku": sku, "quantity": _quantity(quantity[1]) if quantity else 1})
        if not items:
            return "请告诉我商品名称和数量，例如「2 个无线鼠标」。"
        try:
            orders.create_draft(turn_id, items)
        except OrderError as error:
            return str(error)
        return "订单草稿已生成。请核对商品和金额，点击「确认下单」提交。"
    if re.search("确认|提交", message):
        return "请在订单草稿卡片中点击「确认下单」，系统会显示正式订单号。"
    return "我可以帮你查看商品目录、准备订单或查询已确认的订单。试试「查看商品目录」或「查询最近订单」。"
