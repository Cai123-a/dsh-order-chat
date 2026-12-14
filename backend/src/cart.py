from .catalog import product
from .database import connect
from .errors import ApiError
from .orders import MAX_ORDER_LINES, Orders


class Cart:
    def __init__(self, orders: Orders):
        self.orders = orders

    def read(self) -> dict:
        with connect(self.orders.filename) as db:
            rows = db.execute(
                """SELECT products.*, cart_items.quantity FROM cart_items JOIN products USING(sku)
                WHERE customer_id=? ORDER BY sku""", (self.orders.customer_id,),
            )
            items = [
                {**product(row), "quantity": row["quantity"],
                 "subtotalCents": row["price_cents"] * row["quantity"],
                 "available": bool(row["active"]) and row["stock"] >= row["quantity"]}
                for row in rows
            ]
        return {"items": items, "count": sum(item["quantity"] for item in items),
                "subtotalCents": sum(item["subtotalCents"] for item in items)}

    def change(self, sku: str, quantity: int, *, add: bool = False) -> dict:
        with connect(self.orders.filename) as db:
            db.execute("BEGIN IMMEDIATE")
            customer = self.orders.customer_id
            existing = db.execute("SELECT quantity FROM cart_items WHERE customer_id=? AND sku=?", (customer, sku)).fetchone()
            if add:
                quantity += existing["quantity"] if existing else 0
            if quantity == 0:
                db.execute("DELETE FROM cart_items WHERE customer_id=? AND sku=?", (customer, sku))
            else:
                if not existing and db.execute("SELECT COUNT(*) AS n FROM cart_items WHERE customer_id=?", (customer,)).fetchone()["n"] >= MAX_ORDER_LINES:
                    raise ApiError(f"购物车最多可容纳 {MAX_ORDER_LINES} 种商品。", 409)
                item = db.execute("SELECT stock, active FROM products WHERE sku=?", (sku,)).fetchone()
                if not item or not item["active"]:
                    raise ApiError("此商品已下架。", 409)
                if quantity > min(item["stock"], 99):
                    raise ApiError("购买数量超过库存或单品限购 99 件。", 409)
                db.execute(
                    """INSERT INTO cart_items(customer_id, sku, quantity) VALUES (?, ?, ?)
                    ON CONFLICT(customer_id, sku) DO UPDATE SET quantity=excluded.quantity""",
                    (customer, sku, quantity),
                )
        return self.read()
