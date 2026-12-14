import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.src.app import create_app
from backend.src.settings import Config

from .fixtures import FixtureServer
from .mcp_fixture import RESULT
from .test_app import SKILL, checkout_payload


class DshTests(unittest.TestCase):
    def test_operations_tools(self):
        root = self.enterContext(TemporaryDirectory())
        fixture = self.enterContext(FixtureServer())
        config = Config(Path(root)/"shop.db", mode="dsh", api_key="fixture", base_url=fixture.url)
        client = self.enterContext(TestClient(create_app(config), base_url="http://localhost"))
        fixture.tool("mcp__OrderChat__commerce_report", {"topic":"inventory"})
        fixture.reply("库存已核对")
        response = client.post("/api/admin/ontology/assistant", json={"question":"补货建议"})
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn("MS-01",str(fixture.requests[-1]["messages"]))
        names = {tool["name"] for tool in fixture.requests[0]["tools"]}
        self.assertEqual(names,{"mcp__OrderChat__ontology_schema","mcp__OrderChat__ontology_query",
                                "mcp__OrderChat__commerce_report"})

    def test_real_harness_orders_and_extensions(self):
        root = self.enterContext(TemporaryDirectory(prefix="order-chat-dsh-test-"))
        fixture = self.enterContext(FixtureServer())
        config = Config(Path(root) / "orders.sqlite", mode="dsh", api_key="test-fixture", base_url=fixture.url)
        client = self.enterContext(TestClient(create_app(config), base_url="http://127.0.0.1"))

        fixture.tool("mcp__OrderChat__create_order_draft", {"items": [{"sku": "MS-01", "quantity": 2}]})
        fixture.reply("草稿已生成，请确认下单。")
        created = client.post("/api/chat", json={"message": "帮我下单 2 个无线鼠标"})
        self.assertEqual(created.status_code, 200, created.text + "\n" + json.dumps(fixture.requests))
        draft = created.json()["draft"]
        self.assertIsNotNone(draft, json.dumps(fixture.requests[-1], ensure_ascii=False))
        self.assertEqual(draft["totalCents"], 17800)
        self.assertEqual(client.get("/api/orders").json()["orders"], [])
        order = client.post("/api/checkout", json=checkout_payload(client, draft["id"])).json()["order"]

        number = order["orderNo"]
        client.post(f"/api/orders/{number}/pay").raise_for_status()
        client.post(f"/api/orders/{number}/after-sale", json={
            "kind": "cancel_paid", "reason": "PRIVATE-CASE-REASON",
        }).raise_for_status()
        fixture.tool("mcp__OrderChat__get_order", {"order_no": number})
        fixture.reply("已查询订单 " + number)
        found = client.post("/api/chat", json={"message": "查一下 " + number})
        self.assertEqual(found.json()["reply"], "已查询订单 " + number)
        messages = json.dumps(fixture.requests[-1]["messages"])
        self.assertIn(number, messages)
        self.assertIn("cancel_paid", messages)
        self.assertNotIn("PRIVATE-CASE-REASON", messages)

        base = "/api/extensions"
        entries = [
            {"kind": "skill", "markdown": SKILL},
            {"kind": "mcp", "name": "inventory", "config": {"transport": "streamable-http", "url": fixture.url + "/mcp"}},
            {"kind": "mcp", "name": "local_stock", "config": {
                "transport": "stdio", "command": sys.executable, "args": [str(Path(__file__).with_name("mcp_fixture.py"))],
            }},
        ]
        for entry in entries:
            installed = client.post(base, json=entry)
            self.assertEqual(installed.status_code, 201, installed.text)
            saved = installed.json()["extension"]
            url = f"{base}/{saved['kind']}/{saved['name']}"
            self.assertEqual(client.patch(url, json={"enabled": True}).status_code, 200)

        fixture.tool("skill", {"name": "summary"})
        fixture.tool("mcp__inventory__lookup", {})
        fixture.tool("mcp__local_stock__lookup", {})
        fixture.reply(RESULT)
        first = len(fixture.requests)
        extended = client.post("/api/chat", json={"message": "用 summary 查库存"})
        self.assertEqual(extended.status_code, 200, extended.text)
        self.assertEqual(extended.json()["reply"], RESULT)
        self.assertEqual(extended.json()["warnings"], [])
        advertised = {tool["name"] for tool in fixture.requests[first]["tools"]}
        self.assertTrue({"skill", "mcp__inventory__lookup", "mcp__local_stock__lookup"} <= advertised)
        messages = json.dumps(fixture.requests[-1]["messages"])
        self.assertIn("Use a table.", messages)
        self.assertEqual(messages.count(RESULT), 2)

        fixture.reply("已手动加载。")
        manual = client.post("/api/chat", json={"message": "/summary 帮我总结"})
        self.assertEqual(manual.status_code, 200, manual.text)
        self.assertIn('<skill_content name="summary">', str(fixture.requests[-1]["messages"]))

        client.patch(base + "/mcp/inventory", json={"enabled": False})
        client.delete(base + "/mcp/local_stock")
        client.patch(base + "/skill/summary", json={"enabled": False})
        fixture.reply("扩展已停用。")
        self.assertEqual(client.post("/api/chat", json={"message": "检查扩展状态"}).status_code, 200)
        tool_names = {tool["name"] for tool in fixture.requests[-1]["tools"]}
        self.assertEqual(tool_names, {
            "mcp__OrderChat__create_order_draft", "mcp__OrderChat__get_order",
            "mcp__OrderChat__list_orders", "mcp__OrderChat__list_products",
            "mcp__OrderChat__ontology_schema", "mcp__OrderChat__ontology_query",
        })
