import json
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.src.app import create_app
from backend.src.orders import OrderError, Orders
from backend.src.settings import Config

from .fixtures import FixtureServer

SKILL = "---\nname: summary\ndescription: Summarize orders\n---\n\nUse a table."
DELIVERY = {"name": "测试收件人", "phone": "13800000000", "address": "测试市测试区测试街 1 号"}


def checkout_payload(client, draft_id=None, coupon=""):
    args = {"draftId": draft_id, "coupon": coupon}
    quote = client.post("/api/checkout/quote", json=args)
    if quote.status_code != 200:
        raise AssertionError(quote.text)
    return {**args, "key": str(uuid4()), "delivery": DELIVERY, "version": quote.json()["version"]}


class DemoTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory(prefix="order-chat-test-"))
        self.filename = Path(root) / "orders.sqlite"
        self.client = self.enterContext(TestClient(create_app(Config(self.filename)), base_url="http://127.0.0.1"))

    def test_orders(self):
        orders = Orders(self.filename)
        with self.assertRaises(OrderError):
            orders.create_draft(str(uuid4()), [{"sku": "MISSING", "quantity": 1}])
        with self.assertRaises(OrderError):
            orders.create_draft(str(uuid4()), [{"sku": "MS-01", "quantity": False}])
        response = self.client.post("/api/chat", json={"message": "帮我下单 2 个无线鼠标和三把机械键盘"})
        self.assertEqual(response.status_code, 200, response.text)
        draft = response.json()["draft"]
        self.assertEqual(draft["totalCents"], 107500)
        number = draft["orderNo"]
        self.assertEqual(self.client.get("/api/orders/" + number).status_code, 404)
        path = "/api/checkout"
        payload = checkout_payload(self.client, draft["id"])
        self.assertEqual(self.client.post(path, json=payload, headers={"Origin": "https://example.com"}).status_code, 403)
        order = self.client.post(path, json=payload).json()["order"]
        self.assertEqual(order["status"], "pending_payment")
        self.assertEqual(self.client.post(path, json=payload).json()["order"], order)
        self.assertEqual(self.client.get("/api/orders/" + number).json()["order"], order)
        self.assertIn(number, self.client.post("/api/chat", json={"message": "查询最近订单"}).json()["reply"])
        self.assertEqual(self.client.post("/api/chat", json={"message": ""}).status_code, 400)

    def test_read_existing_sqlite_rows(self):
        order_id = str(uuid4())
        number = "ORD-01A2B3C4D5E6"
        snapshot = [{"sku": "MS-01", "name": "无线鼠标", "priceCents": 8900, "quantity": 2, "subtotalCents": 17800}]
        with closing(sqlite3.connect(self.filename)) as db, db:
            db.execute("INSERT INTO orders(id, order_no, items, total_cents, created_at, confirmed_at) VALUES (?, ?, ?, ?, ?, ?)", (
                order_id, number, json.dumps(snapshot), 17800, "2026-12-01T01:02:03.456Z", "2026-12-01T01:03:03.456Z",
            ))
        response = self.client.get("/api/orders/" + number)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["order"]["items"], snapshot)

    def test_extensions(self):
        base = "/api/extensions"
        request = {"kind": "skill", "markdown": SKILL}
        self.assertEqual(self.client.post(base, json={"kind": "skill", "markdown": "# Invalid"}).status_code, 400)
        self.assertEqual(self.client.post(base, json=request).status_code, 201)
        self.assertEqual(self.client.post(base, json=request).status_code, 409)
        self.assertFalse(self.client.get(base).json()["extensions"][0]["enabled"])
        self.assertTrue(self.client.patch(base + "/skill/summary", json={"enabled": True}).json()["extension"]["enabled"])
        self.assertEqual(self.client.delete(base + "/skill/summary").status_code, 204)

        with FixtureServer() as fixture:
            configs = (
                {"transport": "streamable-http", "url": fixture.url + "/mcp", "headers": {"X-Fixture": "fixture-value"}},
                {"transport": "stdio", "command": sys.executable, "args": [str(Path(__file__).with_name("mcp_fixture.py"))]},
            )
            for idx, config in enumerate(configs):
                name = f"inventory-{idx}"
                self.assertEqual(self.client.post(base, json={"kind": "mcp", "name": name, "config": config}).status_code, 201)
                probe = self.client.post(f"{base}/mcp/{name}/test", json={})
                self.assertEqual(probe.status_code, 200, probe.text)
                self.assertEqual(probe.json()["tools"], ["lookup"])
                path = f"{base}/mcp/{name}"
                self.assertTrue(self.client.patch(path, json={"enabled": True}).json()["extension"]["enabled"])
                self.assertFalse(self.client.patch(path, json={"enabled": False}).json()["extension"]["enabled"])
        self.assertNotIn("fixture-value", self.client.get(base).text)

    def test_checkout_inventory_and_fulfillment(self):
        sku = "MS-01"
        self.client.post(f"/api/cart/{sku}", json={"quantity": 2})
        payload = checkout_payload(self.client, coupon="WELCOME10")
        order = self.client.post("/api/checkout", json=payload).json()["order"]
        self.assertEqual(order["discountCents"], 1000)
        self.assertEqual(order["shippingCents"], 1000)
        self.assertEqual(self.client.get("/api/cart").json()["items"], [])
        stock = lambda: next(item["stock"] for item in self.client.get("/api/catalog").json()["items"] if item["sku"] == sku)
        self.assertEqual(stock(), 52)
        number = order["orderNo"]
        self.assertEqual(self.client.post(f"/api/admin/orders/{number}/ship", json={"carrier": "测试物流", "number": "TEST-1"}).status_code, 409)
        other = TestClient(self.client.app, base_url="http://127.0.0.1")
        self.assertEqual(other.get(f"/api/orders/{number}").status_code, 404)
        self.assertEqual(other.post(f"/api/orders/{number}/pay").status_code, 404)
        self.assertEqual(self.client.post(f"/api/orders/{number}/pay").json()["order"]["status"], "paid")
        shipped = self.client.post(f"/api/admin/orders/{number}/ship", json={"carrier": "测试物流", "number": "TEST-1"})
        self.assertEqual(shipped.json()["order"]["tracking"]["number"], "TEST-1")
        self.assertEqual(self.client.post(f"/api/orders/{number}/receive").json()["order"]["status"], "completed")
        self.client.post(f"/api/cart/{sku}", json={"quantity": 1})
        second = self.client.post("/api/checkout", json=checkout_payload(self.client)).json()["order"]
        path = f"/api/orders/{second['orderNo']}/cancel"
        self.assertEqual(self.client.post(path).json()["order"]["status"], "cancelled")
        self.client.post(path)
        self.assertEqual(stock(), 52)

    def test_stale_quote_and_admin_boundary(self):
        secured = self.enterContext(TestClient(
            create_app(Config(self.filename, admin_token="local-test-only")), base_url="http://127.0.0.1",
        ))
        self.assertEqual(secured.get("/api/admin/products").status_code, 401)
        self.assertEqual(secured.get("/api/extensions").status_code, 401)
        auth = {"x-store-admin": "local-test-only"}
        self.client.post("/api/cart/MS-01", json={"quantity": 1})
        payload = checkout_payload(self.client)
        item = next(row for row in secured.get("/api/admin/products", headers=auth).json()["items"] if row["sku"] == "MS-01")
        item["expectedStock"] = item["stock"]
        item["priceCents"] += 500
        self.assertEqual(secured.put("/api/admin/products/MS-01", json=item, headers=auth).status_code, 200)
        self.assertEqual(self.client.post("/api/checkout", json=payload).status_code, 409)
        self.assertEqual(self.client.get("/api/cart").json()["count"], 1)

    def test_only_one_checkout_can_claim_the_last_item(self):
        product = next(item for item in self.client.get("/api/admin/products").json()["items"] if item["sku"] == "ST-01")
        product = {**product, "stock": 1, "expectedStock": product["stock"]}
        self.assertEqual(self.client.put("/api/admin/products/ST-01", json=product).status_code, 200)
        other = TestClient(self.client.app, base_url="http://127.0.0.1")
        for shopper in (self.client, other):
            self.assertEqual(shopper.post("/api/cart/ST-01", json={"quantity": 1}).status_code, 200)
        first, second = checkout_payload(self.client), checkout_payload(other)
        self.assertEqual(self.client.post("/api/checkout", json=first).status_code, 200)
        self.assertEqual(other.post("/api/checkout", json=second).status_code, 409)
        self.assertEqual(self.client.put("/api/admin/products/ST-01", json={**product, "expectedStock": 1}).status_code, 409)
