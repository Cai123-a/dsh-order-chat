import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .catalog import Catalog
from .orders import OrderError, OrderItems, Orders, public_order


def main() -> None:
    orders = Orders(Path(os.environ["ORDER_CHAT_DB"]), os.environ.get("ORDER_CHAT_CUSTOMER"))
    catalog = Catalog(orders.filename)
    turn_id = os.environ["ORDER_CHAT_TURN"]
    service = FastMCP("OrderChat")

    @service.tool()
    def list_products(query: str = "", max_price_cents: int | None = None) -> str:
        """查询在售商品、价格和库存。query 可按名称、类别或 SKU 筛选，价格单位为人民币分。"""
        key = query.strip().casefold()
        items = [item for item in catalog.list()
                 if key in " ".join((item["name"], item["category"], item["sku"])).casefold()
                 and (max_price_cents is None or item["priceCents"] <= max_price_cents)]
        return json.dumps(items[:60], ensure_ascii=False)

    @service.tool()
    def create_order_draft(items: OrderItems) -> str:
        """按 SKU 和数量准备订单草稿。前端人工确认后才会生成正式订单。"""
        try:
            draft = orders.create_draft(turn_id, items)
            result = {key: draft[key] for key in ("status", "items", "totalCents")}
        except OrderError as error:
            result = {"error": str(error)}
        return json.dumps(result, ensure_ascii=False)

    @service.tool()
    def get_order(order_no: str) -> str:
        """用完整订单号查询当前顾客的订单、物流和售后进度。"""
        return json.dumps(public_order(orders.get(order_no)), ensure_ascii=False)

    @service.tool()
    def list_orders() -> str:
        """按确认时间倒序列出最近 5 笔已确认订单。"""
        return json.dumps([public_order(order) for order in orders.recent(5)], ensure_ascii=False)

    service.run(transport="stdio")


if __name__ == "__main__":
    main()
