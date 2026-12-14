import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .orders import CATALOG, OrderError, OrderItems, Orders


def main() -> None:
    orders = Orders(Path(os.environ["ORDER_CHAT_DB"]))
    turn_id = os.environ["ORDER_CHAT_TURN"]
    service = FastMCP("OrderChat")

    @service.tool()
    def list_products() -> str:
        """列出商品 SKU、名称及价格。金额单位为人民币分。"""
        return json.dumps(CATALOG, ensure_ascii=False)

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
        """用完整订单号查询一笔已确认订单。"""
        return json.dumps(orders.get(order_no), ensure_ascii=False)

    @service.tool()
    def list_orders() -> str:
        """按确认时间倒序列出最近 5 笔已确认订单。"""
        return json.dumps(orders.recent(5), ensure_ascii=False)

    service.run(transport="stdio")


if __name__ == "__main__":
    main()
