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
        path = f"/api/drafts/{draft['id']}/confirm"
        self.assertEqual(self.client.post(path, json={}, headers={"Origin": "https://example.com"}).status_code, 403)
        order = self.client.post(path, json={}).json()["order"]
        self.assertEqual(order["status"], "confirmed")
        self.assertEqual(self.client.post(path, json={}).json()["order"], order)
        self.assertEqual(self.client.get("/api/orders/" + number).json()["order"], order)
        self.assertIn(number, self.client.post("/api/chat", json={"message": "查询最近订单"}).json()["reply"])
        self.assertEqual(self.client.post("/api/chat", json={"message": ""}).status_code, 400)

    def test_read_existing_sqlite_rows(self):
        order_id = str(uuid4())
        number = "ORD-01A2B3C4D5E6"
        snapshot = [{"sku": "MS-01", "name": "无线鼠标", "priceCents": 8900, "quantity": 2, "subtotalCents": 17800}]
        with closing(sqlite3.connect(self.filename)) as db, db:
            db.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", (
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
