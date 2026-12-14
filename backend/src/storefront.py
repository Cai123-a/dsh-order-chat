import json
from datetime import timezone
from pydantic import AwareDatetime
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, StringConstraints, ValidationError, field_validator

from .database import connect, utc_now
from .cart import Cart
from .after_sales import AfterSales
from .catalog import Catalog
from .errors import ApiError
from .orders import Orders
from .payments import checkout as payment_checkout
from .settings import Config

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Sku = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9-]{2,20}$")]
Coupon = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, max_length=40)]


class ReviewText(BaseModel):
    stars: int = Field(strict=True, ge=1, le=5)
    body: Text


class Promotion(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9-]{3,40}$")
    minimum: int = Field(gt=0, le=100000000)
    discount: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=1000000)
    ends: AwareDatetime


class Quantity(BaseModel):
    quantity: Annotated[int, Field(strict=True, ge=0, le=99)]


class Delivery(BaseModel):
    name: Text
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[+0-9() -]{7,22}$")]
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=250)]

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        if not 7 <= sum(char.isdigit() for char in value) <= 15:
            raise ValueError("请输入有效的电话号码。")
        return value


class Preview(BaseModel):
    coupon: Coupon = ""
    draftId: UUID | None = None


class Checkout(Preview):
    key: UUID
    version: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    delivery: Delivery


class Product(BaseModel):
    family: str = Field(default="", max_length=60)
    variant: str = Field(default="", max_length=60)
    name: Text
    category: Text
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    priceCents: Annotated[int, Field(strict=True, ge=1, le=100_000_000)]
    stock: Annotated[int, Field(strict=True, ge=0, le=100_000)]
    active: Annotated[bool, Field(strict=True)] = True
    imageUrl: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""

    @field_validator("imageUrl")
    @classmethod
    def valid_image(cls, value: str) -> str:
        if value:
            url = urlsplit(value)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("图片链接须为 HTTPS 地址。")
        return value


class NewProduct(Product):
    sku: Sku


class UpdateProduct(Product):
    expectedStock: Annotated[int, Field(strict=True, ge=0)]


class Tracking(BaseModel):
    carrier: Text
    number: Text


class AfterSaleRequest(BaseModel):
    quantities: dict[Sku, Annotated[int, Field(strict=True, ge=0, le=99)]] | None = None
    kind: Literal["cancel_paid", "return"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]


class Review(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    returnAddress: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class ReceiveReturn(Review):
    restock: Annotated[bool, Field(strict=True)]
    accepted: dict[Sku, Annotated[int, Field(strict=True, ge=0, le=99)]] | None = None


def store_routes(config: Config, read_json) -> APIRouter:
    router = APIRouter(prefix="/api")
    catalog = Catalog(config.filename)
    after_sales = AfterSales(config.filename)

    def orders(request: Request) -> Orders:
        return Orders(config.filename, request.state.customer)

    async def body(request: Request, schema: type[BaseModel]):
        try:
            return schema.model_validate(await read_json(request))
        except ValidationError as error:
            first = error.errors(include_input=False)[0]
            field = ".".join(str(part) for part in first["loc"])
            labels = {"delivery.name": "收件人", "delivery.phone": "联系电话", "delivery.address": "收货地址",
                      "priceCents": "商品价格", "stock": "库存", "quantity": "购买数量", "sku": "商品编号",
                      "name": "商品名称", "category": "商品分类", "carrier": "承运商", "number": "运单号",
                      "imageUrl": "商品图片链接", "reason": "售后原因", "note": "处理说明"}
            raise ApiError("请检查" + labels.get(field, "提交内容") + "。") from error

    @router.get("/reviews/{sku}")
    def reviews(sku: Sku):
        with connect(config.filename) as db:
            rows = db.execute("SELECT stars,body FROM reviews WHERE sku=? ORDER BY customer LIMIT 50", (sku,))
            return {"items": [dict(row) for row in rows]}

    @router.put("/reviews/{sku}")
    def review(sku: Sku, request: Request, data: ReviewText):
        with connect(config.filename) as db:
            rows = db.execute("SELECT items FROM orders WHERE customer_id=? AND stage='completed'",
                              (request.state.customer,))
            if not any(item["sku"] == sku for row in rows for item in json.loads(row["items"])):
                raise ApiError("确认收货后才能评价此商品。", 403)
            db.execute("""INSERT INTO reviews VALUES(?,?,?,?) ON CONFLICT(customer,sku)
                          DO UPDATE SET stars=excluded.stars,body=excluded.body""",
                       (request.state.customer, sku, data.stars, data.body))
        return {"ok": True}

    @router.put("/address")
    def address(request: Request, data: Delivery):
        if not request.state.user:
            raise ApiError("请登录。", 401)
        with connect(config.filename) as db:
            db.execute("UPDATE members SET address=? WHERE id=?", (data.model_dump_json(), request.state.customer))
        return {"ok": True}

    @router.get("/admin/report")
    def report():
        with connect(config.filename) as db:
            totals = db.execute("""SELECT coalesce(sum(CASE WHEN amount>0 THEN amount ELSE 0 END),0) AS income,
                coalesce(-sum(CASE WHEN amount<0 THEN amount ELSE 0 END),0) AS refunds FROM ledger""").fetchone()
            pending = db.execute("SELECT count(*) AS n FROM orders WHERE stage='paid'").fetchone()["n"]
            cases = db.execute("SELECT count(*) AS n FROM after_sales WHERE state IN ('pending','in_transit')").fetchone()["n"]
            entries = [dict(r) for r in db.execute("SELECT * FROM ledger ORDER BY created DESC LIMIT 200")]
            exceptions = [dict(r) for r in db.execute("""SELECT order_no,state,amount FROM payments WHERE state='mismatch'
                UNION ALL SELECT order_no,state,amount FROM refund_jobs WHERE state<>'succeeded'""")]
            return {"exceptions": exceptions, "income": int(totals["income"]), "refunds": int(totals["refunds"]), "pending": pending, "cases": cases, "entries": entries}

    @router.get("/admin/coupons")
    def coupons():
        with connect(config.filename) as db:
            return {"items": [dict(r) for r in db.execute("""SELECT *, (SELECT count(*) AS n FROM orders
                WHERE coupon=code AND stage<>'cancelled') AS used FROM coupons ORDER BY ends DESC""")]}

    @router.post("/admin/coupons")
    def create_coupon(data: Promotion):
        ends = data.ends.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        if data.discount >= data.minimum or ends <= utc_now() or data.code == "WELCOME10":
            raise ApiError("请检查优惠门槛、优惠码和截止日期。")
        with connect(config.filename) as db:
            if not db.execute("INSERT INTO coupons VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING",
                              (data.code, data.minimum, data.discount, data.quota, ends)).rowcount:
                raise ApiError("优惠码已存在。", 409)
        return {"ok": True}

    @router.get("/cart")
    def read_cart(request: Request):
        return Cart(orders(request)).read()

    @router.put("/cart/{sku}")
    async def update_cart(sku: Sku, request: Request):
        change = await body(request, Quantity)
        return Cart(orders(request)).change(sku, change.quantity)

    @router.post("/cart/{sku}")
    async def add_to_cart(sku: Sku, request: Request):
        change = await body(request, Quantity)
        if not change.quantity:
            raise ApiError("至少添加 1 件商品。")
        return Cart(orders(request)).change(sku, change.quantity, add=True)

    @router.post("/checkout/quote")
    async def checkout_preview(request: Request):
        change = await body(request, Preview)
        return orders(request).preview(change.coupon, str(change.draftId) if change.draftId else None)

    @router.post("/checkout")
    async def checkout(request: Request):
        change = await body(request, Checkout)
        return {"order": orders(request).submit(
            str(change.key), change.version, change.delivery.model_dump(), change.coupon,
            str(change.draftId) if change.draftId else None,
        )}

    @router.post("/orders/{number}/after-sale", status_code=201)
    async def request_after_sale(number: str, request: Request):
        data = await body(request, AfterSaleRequest)
        return {"afterSale": after_sales.request(request.state.customer, number.upper(), data.kind, data.reason, data.quantities)}

    @router.post("/after-sales/{case_id}/tracking")
    async def send_return_tracking(case_id: UUID, request: Request):
        tracking = await body(request, Tracking)
        return {"afterSale": after_sales.send_tracking(request.state.customer, str(case_id), tracking.model_dump())}

    @router.post("/orders/{number}/{action}")
    def order_action(number: str, action: Literal["pay", "cancel", "receive"], request: Request):
        if action == "pay" and config.stripe_key:
            return payment_checkout(config, request.state.customer, number.upper(), request.url.hostname)
        return {"order": orders(request).transition(number.upper(), action)}

    @router.get("/admin/products")
    def all_products():
        return {"items": catalog.list(include_inactive=True)}

    @router.get("/admin/inventory/movements")
    def inventory_movements(sku: Annotated[str, Query(max_length=20)] = "", before: Annotated[int, Query(gt=0)] | None = None):
        return catalog.movements(sku.strip().upper(), before)

    @router.post("/admin/products", status_code=201)
    async def new_product(request: Request):
        fields = await body(request, NewProduct)
        return {"product": catalog.save(fields.sku, fields.model_dump(), create=True)}

    @router.put("/admin/products/{sku}")
    async def save_product(sku: Sku, request: Request):
        fields = await body(request, UpdateProduct)
        return {"product": catalog.save(sku, fields.model_dump())}

    @router.get("/admin/orders")
    def all_orders(search: str = "", stage: str = "", page: int = Query(1, ge=1, le=100000)):
        return {"orders": Orders(config.filename).recent(25, admin=True, search=search.strip(),
                                                        stage=stage, offset=(page-1)*25)}

    @router.post("/admin/orders/{number}/ship")
    async def ship_order(number: str, request: Request):
        tracking = await body(request, Tracking)
        return {"order": Orders(config.filename).transition(number.upper(), "ship", tracking.model_dump())}

    @router.get("/admin/after-sales")
    def all_cases(page: int = Query(1, ge=1, le=100000), state: Literal["", "pending", "awaiting_shipment", "in_transit", "refunded", "rejected"] = ""):
        return {"cases": after_sales.list(state, (page-1)*100)}

    @router.post("/admin/after-sales/{case_id}/receive")
    async def receive_return(case_id: UUID, request: Request):
        data = await body(request, ReceiveReturn)
        return {"afterSale": after_sales.review(str(case_id), "receive", data.note, data.restock, accepted=data.accepted)}

    @router.post("/admin/after-sales/{case_id}/{action}")
    async def review_case(case_id: UUID, action: Literal["approve", "reject"], request: Request):
        data = await body(request, Review)
        if action == "reject" and not data.note:
            raise ApiError("请填写驳回原因。")
        return {"afterSale": after_sales.review(str(case_id), action, data.note, return_address=data.returnAddress)}

    return router
