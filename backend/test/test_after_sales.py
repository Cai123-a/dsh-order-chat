import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.src.app import create_app
from backend.src.database import connect, initialize
from backend.src.orders import Orders, public_order
from backend.src.settings import Config

from .test_app import checkout_payload

AUTH = {"x-store-admin": "test-operations"}
TRACKING = {"carrier": "测试物流", "number": "RETURN-001"}


class AfterSalesTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory(prefix="order-chat-after-sales-"))
        self.filename = Path(root) / "orders.sqlite"
        self.app = create_app(Config(self.filename, admin_token=AUTH["x-store-admin"]))
        self.client = self.enterContext(TestClient(self.app, base_url="http://127.0.0.1"))
        self.other = self.enterContext(TestClient(self.app, base_url="http://127.0.0.1"))

    def paid(self):
        self.client.post("/api/cart/MS-01", json={"quantity": 2}).raise_for_status()
        order = self.client.post("/api/checkout", json=checkout_payload(self.client)).json()["order"]
        self.client.post(f"/api/orders/{order['orderNo']}/pay").raise_for_status()
        return order

    def test_existing_inventory_snapshot_and_manual_adjustment(self):
        with connect(self.filename) as db:
            db.execute("DELETE FROM stock_movements WHERE sku='MS-01'")
            db.execute("UPDATE products SET stock=12 WHERE sku='MS-01'")
        initialize(self.filename)
        initialize(self.filename)
        path = "/api/admin/inventory/movements?sku=MS-01"
        rows = self.client.get(path, headers=AUTH).json()["items"]
        self.assertEqual([(row["reason"], row["afterStock"]) for row in rows], [("opening_balance", 12)])
        item = next(row for row in self.client.get("/api/admin/products", headers=AUTH).json()["items"] if row["sku"] == "MS-01")
        self.client.put("/api/admin/products/MS-01", json={**item, "stock": 20, "expectedStock": 12}, headers=AUTH).raise_for_status()
        row = self.client.get(path, headers=AUTH).json()["items"][0]
        self.assertEqual((row["reason"], row["delta"], row["beforeStock"], row["afterStock"]), ("adjustment", 8, 12, 20))

    def test_paid_cancel_blocks_shipment_and_releases_stock_once(self):
        order = self.paid()
        number = order["orderNo"]
        request = f"/api/orders/{number}/after-sale"
        payload = {"kind": "cancel_paid", "reason": "重复购买，申请退款"}
        self.assertEqual(self.other.post(request, json=payload).status_code, 404)
        case = self.client.post(request, json=payload).json()["afterSale"]
        self.assertEqual(self.client.post(request, json=payload).json()["afterSale"]["id"], case["id"])
        ship = f"/api/admin/orders/{number}/ship"
        self.assertEqual(self.client.post(ship, json=TRACKING, headers=AUTH).status_code, 409)
        approve = f"/api/admin/after-sales/{case['id']}/approve"
        self.assertEqual(self.client.post(approve, json={}).status_code, 401)
        result = self.client.post(approve, json={}, headers=AUTH).json()["afterSale"]
        self.assertEqual(result["state"], "refunded")
        self.assertEqual(result["refundCents"], order["totalCents"])
        self.assertEqual(self.client.post(approve, json={}, headers=AUTH).json()["afterSale"], result)
        entries = self.client.get("/api/admin/inventory/movements?sku=MS-01", headers=AUTH).json()["items"]
        self.assertEqual([(row["reason"], row["delta"]) for row in entries if row["orderNo"] == number],
                         [("cancel_paid", 2), ("checkout", -2)])
        self.assertEqual(entries[0]["afterStock"], 54)
        order = self.client.get(f"/api/orders/{number}").json()["order"]
        self.assertEqual(order["status"], "refunded")
        self.assertNotIn("reason", public_order(order)["afterSale"])

    def test_return_requires_approval_tracking_and_receipt(self):
        for restock in (False, True):
            with self.subTest(restock=restock):
                order = self.paid()
                number = order["orderNo"]
                self.client.post(f"/api/admin/orders/{number}/ship", json=TRACKING, headers=AUTH).raise_for_status()
                path = f"/api/orders/{number}/after-sale"
                payload = {"kind": "return", "reason": "商品不合适，需要退回"}
                rejected = self.client.post(path, json=payload).json()["afterSale"]
                url = f"/api/admin/after-sales/{rejected['id']}/reject"
                self.assertEqual(self.client.post(url, json={}, headers=AUTH).status_code, 400)
                self.assertEqual(self.client.post(url, json={"note": "请补充信息"}, headers=AUTH).status_code, 200)
                case = self.client.post(path, json=payload).json()["afterSale"]
                self.assertNotEqual(rejected["id"], case["id"])
                admin = f"/api/admin/after-sales/{case['id']}"
                customer = f"/api/after-sales/{case['id']}/tracking"
                self.assertEqual(self.client.post(customer, json=TRACKING).status_code, 409)
                self.assertEqual(self.client.post(admin + "/approve", json={}, headers=AUTH).status_code, 400)
                approved = self.client.post(admin + "/approve", json={"returnAddress": "测试市测试路1号售后组"}, headers=AUTH)
                self.assertEqual(approved.json()["afterSale"]["state"], "awaiting_shipment")
                self.assertEqual(self.other.post(customer, json=TRACKING).status_code, 404)
                self.assertEqual(self.client.post(admin + "/receive", json={"restock": restock}, headers=AUTH).status_code, 409)
                self.assertEqual(self.client.post(customer, json=TRACKING).json()["afterSale"]["state"], "in_transit")
                response = self.client.post(admin + "/receive", json={"restock": restock}, headers=AUTH)
                result = response.json()["afterSale"]
                self.assertEqual(result["state"], "refunded")
                self.assertEqual(result["restocked"], restock)
                self.assertEqual(self.client.post(admin + "/receive", json={"restock": restock}, headers=AUTH).json()["afterSale"], result)
                entries = self.client.get("/api/admin/inventory/movements?sku=MS-01", headers=AUTH).json()["items"]
                deltas = [item["delta"] for item in entries if item["orderNo"] == number]
                self.assertEqual(deltas, [2, -2] if restock else [-2])
