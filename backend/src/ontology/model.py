from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..database import connect, utc_now
from ..errors import ApiError

# Only these projections can be mapped. Model definitions cannot supply SQL.
SOURCES = {
    "Customer": ("顾客", "members", "id kind"),
    "Product": ("商品", "products.family", "id name category"),
    "SKU": ("商品规格", "products", "id product name variant priceCents active"),
    "Inventory": ("库存", "products.stock", "id warehouse available reserved"),
    "Warehouse": ("仓库", "单仓配置", "id name"),
    "Order": ("订单", "orders", "id customer status totalCents coupon created"),
    "OrderItem": ("订单明细", "orders.items", "id order sku quantity subtotalCents"),
    "Payment": ("收支流水", "ledger", "id order amountCents channel created"),
    "AfterSale": ("售后单", "after_sales", "id order kind state refundCents"),
    "Shipment": ("物流", "orders.tracking", "id order carrier number"),
    "Coupon": ("优惠券", "coupons", "id minimum discount quota ends"),
    "Ticket": ("客服工单", "tickets", "id customer state created"),
}
# Source, relation label, target, source field, target field.
LINKS = [
    ("Customer", "创建", "Order", "id", "customer"),
    ("Customer", "提交", "Ticket", "id", "customer"),
    ("Order", "包含", "OrderItem", "id", "order"),
    ("OrderItem", "对应", "SKU", "sku", "id"),
    ("SKU", "属于", "Product", "product", "id"),
    ("SKU", "库存", "Inventory", "id", "id"),
    ("Inventory", "存放于", "Warehouse", "warehouse", "id"),
    ("Order", "支付与退款", "Payment", "id", "order"),
    ("Order", "申请", "AfterSale", "id", "order"),
    ("Order", "配送", "Shipment", "id", "order"),
    ("Order", "使用", "Coupon", "coupon", "id"),
]
WORKFLOWS = [
    dict(object="Order", name="创建订单", role="顾客", condition="报价与库存有效，顾客确认", tab="#cart"),
    dict(object="Order", name="取消订单", role="订单本人", condition="待付款", tab="#orders"),
    dict(
        object="AfterSale",
        name="申请退款",
        role="订单本人",
        condition="已付款且无进行中的售后",
        tab="#orders",
    ),
    dict(
        object="AfterSale",
        name="审核退款",
        role="客服、管理员",
        condition="待审核，退货须验收后退款",
        tab="after-sales",
    ),
    dict(
        object="Coupon",
        name="创建优惠券",
        role="商品运营、管理员",
        condition="优惠低于门槛，截止时间有效",
        tab="coupons",
    ),
]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,39}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ObjectType(StrictModel):
    label: Label
    source: Key
    fields: dict[Key, Label] = Field(min_length=1, max_length=24)
    x: int = Field(ge=-3000, le=3000)
    y: int = Field(ge=-3000, le=3000)


class Link(StrictModel):
    start: Key
    end: Key
    label: Label
    left: Key
    right: Key


class Rules(StrictModel):
    horizon: int = Field(default=7, ge=1, le=90)
    inactiveDays: int = Field(default=30, ge=1, le=89)
    spendCents: int = Field(default=100000, ge=1, le=100000000)
    maxAdjustment: int = Field(default=100, ge=1, le=100000)
    maxDiscount: int = Field(default=20, ge=1, le=95)


class Model(StrictModel):
    objects: dict[Key, ObjectType] = Field(min_length=1, max_length=32)
    links: list[Link] = Field(max_length=80)
    rules: Rules
    enabled: list[Literal["stock", "price", "ship"]] = Field(max_length=3)

    @model_validator(mode="after")
    def valid_mapping(self):
        for key, obj in self.objects.items():
            if obj.source not in SOURCES or (key in SOURCES and key != obj.source):
                raise ValueError("未知或不匹配的数据源")
            if "id" not in obj.fields or not set(obj.fields) <= set(SOURCES[obj.source][2].split()):
                raise ValueError("属性必须包含 id 且来自所选数据源")
        if not SOURCES.keys() <= self.objects.keys():
            raise ValueError("请保留内置对象")
        seen = set()
        for link in self.links:
            start = self.objects.get(link.start)
            end = self.objects.get(link.end)
            if not start or not end or link.left not in start.fields or link.right not in end.fields:
                raise ValueError("关系引用了不存在的对象或属性")
            pair = (start.source, end.source, link.left, link.right)
            if pair not in {(a, b, l, r) for a, _, b, l, r in LINKS} or (link.start, link.end) in seen:
                raise ValueError("关系重复或不支持此关联键")
            seen.add((link.start, link.end))
        return self


def defaults():
    positions = {
        "Customer": (0, 1),
        "Ticket": (1, 0),
        "Order": (1, 1),
        "OrderItem": (2, 1),
        "SKU": (3, 1),
        "Product": (4, 0),
        "Inventory": (4, 2),
        "Warehouse": (5, 2),
        "Payment": (2, 0),
        "AfterSale": (2, 2),
        "Shipment": (2, 3),
        "Coupon": (2, 4),
    }
    objects = {}
    for key, (label, _, fields) in SOURCES.items():
        x, y = positions[key]
        objects[key] = ObjectType(
            label=label, source=key, x=x * 224, y=y * 104, fields={name: name for name in fields.split()}
        )
    return Model(
        objects=objects,
        rules=Rules(),
        enabled=["stock", "price", "ship"],
        links=[Link(start=a, label=name, end=b, left=l, right=r) for a, name, b, l, r in LINKS],
    )


def current(db, version=None):
    if version == 0:
        return 0, defaults()
    row = (
        db.execute("SELECT * FROM ontology_versions WHERE id=?", (version,))
        if version is not None
        else db.execute("SELECT * FROM ontology_versions ORDER BY id DESC LIMIT 1")
    ).fetchone()
    if row:
        return row["id"], Model.model_validate_json(row["model"])
    if version is not None:
        raise ApiError("版本不存在。", 404)
    return 0, defaults()


def publish(filename, expected, model, actor):
    with connect(filename) as db:
        db.execute("BEGIN IMMEDIATE")
        if current(db)[0] != expected:
            raise ApiError("已有新版本，请刷新再编辑。", 409)
        return db.execute(
            "INSERT INTO ontology_versions(model,actor,created) VALUES(?,?,?) RETURNING id",
            (model.model_dump_json(), actor, utc_now()),
        ).fetchone()["id"]


def check_action(db, action, version):
    active, model = current(db)
    if active != version or action not in model.enabled:
        raise ApiError("模型已变更或动作已停用，请重新查询。", 409)
    return model.rules
