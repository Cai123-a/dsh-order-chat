import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .database import connect
from .ontology.analysis import Report, analyze
from .ontology.model import current
from .ontology.query import PUBLIC, Query, query
from .postgres import Postgres
from .catalog import Catalog
from .orders import OrderError, OrderItems, Orders, public_order


def main() -> None:
    location = Path(os.environ["ORDER_CHAT_DB"])
    if os.environ.get("ORDER_CHAT_PG"):
        location = Postgres(location.parent, os.environ["ORDER_CHAT_PG"])
    orders = Orders(location, os.environ.get("ORDER_CHAT_CUSTOMER"))
    catalog = Catalog(orders.filename)
    turn_id = os.environ["ORDER_CHAT_TURN"]
    service = FastMCP("OrderChat")

    operations = os.environ.get("ORDER_CHAT_OPERATIONS") == "1"
    owner = None if operations else orders.customer_id
    if not operations and not owner:
        raise ValueError("缺少顾客身份")

    @service.tool()
    def ontology_schema() -> dict:
        """查看业务对象、属性和可双向遍历的关系。"""
        with connect(location) as db:
            version, model = current(db)
            objects = {key: obj for key,obj in model.objects.items() if operations or obj.source in PUBLIC}
            return {"version":version, "objects":{k:{"label":o.label,"fields":[f for f in o.fields
                    if operations or f not in {"customer","reserved","warehouse","coupon"}]} for k,o in objects.items()},
                    "links":[r.model_dump() for r in model.links if r.start in objects and r.end in objects],
                    "rules":model.rules.model_dump() if operations else {}}

    @service.tool()
    def ontology_query(object_type: str, field: str = "id", value: str = "", path: list[str] | None = None) -> dict:
        """业务对象等值查询。path 是依次关联的目标类型，如从 Order 经 OrderItem 到 SKU。最多 25 条。"""
        with connect(location) as db:
            return query(db, Query(object=object_type,field=field,value=value,path=path or []), customer=owner)

    if operations:
        @service.tool()
        def commerce_report(topic: str, sku: str = "", target: str = "", percent: int = 10) -> dict:
            """sales 七天销售对比、inventory 补货、returns 退款、marketing 召回、impact 降价、crossSell 交叉推荐。"""
            with connect(location) as db:
                return analyze(db, Report(topic=topic,sku=sku,target=target,percent=percent))

        service.run(transport="stdio")
        return

    @service.tool()
    def list_products(query: str = "", max_price_cents: int | None = None) -> str:
        """查询在售商品、价格和库存。query 可按名称、类别或 SKU 筛选，价格单位为人民币分。"""
        key = query.strip().casefold()
        items = [item for item in catalog.list()
                 if key in " ".join((item["name"], item["category"], item["sku"], item["family"], item["variant"])).casefold()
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
