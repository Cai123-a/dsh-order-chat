from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, StringConstraints, ValidationError, field_validator

from .cart import Cart
from .after_sales import AfterSales
from .catalog import Catalog
from .errors import ApiError
from .orders import Orders
from .settings import Config

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Sku = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9-]{2,20}$")]
Coupon = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, max_length=40)]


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
    kind: Literal["cancel_paid", "return"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]


class Review(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    returnAddress: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class ReceiveReturn(Review):
    restock: Annotated[bool, Field(strict=True)]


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
        return {"afterSale": after_sales.request(request.state.customer, number.upper(), data.kind, data.reason)}

    @router.post("/after-sales/{case_id}/tracking")
    async def send_return_tracking(case_id: UUID, request: Request):
        tracking = await body(request, Tracking)
        return {"afterSale": after_sales.send_tracking(request.state.customer, str(case_id), tracking.model_dump())}

    @router.post("/orders/{number}/{action}")
    def order_action(number: str, action: Literal["pay", "cancel", "receive"], request: Request):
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
    def all_orders():
        return {"orders": Orders(config.filename).recent(100, admin=True)}

    @router.post("/admin/orders/{number}/ship")
    async def ship_order(number: str, request: Request):
        tracking = await body(request, Tracking)
        return {"order": Orders(config.filename).transition(number.upper(), "ship", tracking.model_dump())}

    @router.get("/admin/after-sales")
    def all_cases(state: Literal["", "pending", "awaiting_shipment", "in_transit", "refunded", "rejected"] = ""):
        return {"cases": after_sales.list(state)}

    @router.post("/admin/after-sales/{case_id}/receive")
    async def receive_return(case_id: UUID, request: Request):
        data = await body(request, ReceiveReturn)
        return {"afterSale": after_sales.review(str(case_id), "receive", data.note, data.restock)}

    @router.post("/admin/after-sales/{case_id}/{action}")
    async def review_case(case_id: UUID, action: Literal["approve", "reject"], request: Request):
        data = await body(request, Review)
        if action == "reject" and not data.note:
            raise ApiError("请填写驳回原因。")
        return {"afterSale": after_sales.review(str(case_id), action, data.note, return_address=data.returnAddress)}

    return router
