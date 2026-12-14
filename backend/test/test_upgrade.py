import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient

from backend.src.app import create_app
from backend.src.database import connect, initialize
from backend.src.migrations import expire
from backend.src.settings import Config
from .test_app import checkout_payload, DELIVERY, SKILL

AUTH = {"x-store-admin": "test-admin"}
CREDENTIALS = {"login": "sample", "password": "local-example-only"}
TRACKING = {"carrier": "Demo", "number": "ABC"}


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        self.app = create_app(Config(self.path, admin_token="test-admin"))
        self.client = self.enterContext(TestClient(self.app, base_url="http://localhost"))
        self.client.post("/api/cart/MS-01", json={"quantity": 3}).raise_for_status()

    def order(self, coupon=""):
        data = checkout_payload(self.client, coupon=coupon)
        return self.client.post("/api/checkout", json=data).json()["order"]["orderNo"]

    def test_accounts_and_roles(self):
        c = self.client
        c.post("/api/account/register", json=CREDENTIALS).raise_for_status()
        self.assertEqual(c.get("/api/cart").json()["count"], 3)
        c.put("/api/address", json=DELIVERY).raise_for_status()
        number = self.order()
        c.post("/api/chat", json={"message": "查询最近订单"}).raise_for_status()
        self.assertEqual(c.get("/api/admin/team").status_code, 403)
        other = TestClient(self.app, base_url="http://localhost")
        self.assertEqual(other.get("/api/orders/" + number).status_code, 404)
        other.post("/api/account/login", json=CREDENTIALS).raise_for_status()
        self.assertEqual(other.get("/api/health").json()["user"]["address"], DELIVERY)
        self.assertEqual(len(other.get("/api/history").json()["messages"]), 2)
        other.get("/api/orders/" + number).raise_for_status()
        admin = TestClient(self.app, base_url="http://localhost")
        admin.put("/api/admin/team/sample", json={"role":"finance"}, headers=AUTH).raise_for_status()
        self.assertIsNone(c.get("/api/health").json()["user"])
        c.post("/api/account/login", json=CREDENTIALS).raise_for_status()
        c.get("/api/admin/report").raise_for_status()
        self.assertEqual(c.get("/api/admin/orders").status_code, 403)
        self.assertEqual(c.get("/api/extensions").status_code, 403)

    def test_expire_and_reopen(self):
        number = self.order()
        initialize(self.path)
        with connect(self.path) as db:
            db.execute("UPDATE orders SET expires='2001'")
        self.assertEqual(self.client.post("/api/orders/" + number + "/pay").status_code, 409)
        expire(self.path)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT stock FROM products WHERE sku='MS-01'").fetchone()[0], 54)
            self.assertEqual(db.execute("SELECT count(*) FROM ledger").fetchone()[0], 0)

    def test_split_refunds(self):
        c = self.client
        c.post("/api/admin/coupons", headers=AUTH, json={"code":"NEW", "minimum":5000, "discount":1001,
               "quota":1, "ends":"2099-01-01T00:00:00Z"}).raise_for_status()
        number = self.order("NEW")
        path = "/api/orders/" + number
        c.post(path + "/pay").raise_for_status()
        c.post("/api/admin/orders/" + number + "/ship", json=TRACKING, headers=AUTH).raise_for_status()
        for quantity in [1, 2]:
            data = {"kind":"return", "reason":"申请退货", "quantities":{"MS-01":quantity}}
            case = c.post(path + "/after-sale", json=data).json()["afterSale"]["id"]
            admin = "/api/admin/after-sales/" + case
            c.post(admin + "/approve", headers=AUTH, json={"returnAddress":"地址信息123"}).raise_for_status()
            c.post("/api/after-sales/" + case + "/tracking", json=TRACKING).raise_for_status()
            for _ in range(2):
                c.post(admin + "/receive", headers=AUTH, json={"restock":False,"accepted":{"MS-01":1}}).raise_for_status()
            self.assertEqual(c.get(path).json()["order"]["status"], "shipped" if quantity == 1 else "refunded")
        report = c.get("/api/admin/report", headers=AUTH).json()
        self.assertEqual(report["income"], 26699)
        self.assertEqual(report["refunds"], report["income"])
        self.assertEqual(len(report["entries"]), 3)
        stock = {row["sku"]:row["stock"] for row in c.get("/api/catalog").json()["items"]}
        self.assertEqual(stock["MS-01"], 53)

    def test_channel_callback_and_late_payment(self):
        import hashlib
        import hmac
        import json
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from backend.src.payments import reconcile

        config = Config(self.path, stripe_key="sk_test_fixture", webhook_key="whsec_fixture", admin_token="test")
        c = TestClient(create_app(config), base_url="http://localhost")
        c.cookies.update(self.client.cookies)
        for index in range(2):
            if index:
                self.client.post("/api/cart/MS-01", json={"quantity": 3}).raise_for_status()
            number = self.order()
            session = SimpleNamespace(id="cs_" + str(index), url="https://example.com")
            with patch("backend.src.payments.stripe.checkout.Session.create", return_value=session):
                c.post("/api/orders/" + number + "/pay").raise_for_status()
            if index:
                c.post("/api/orders/" + number + "/cancel").raise_for_status()
            payload = json.dumps({"object":"event", "type":"checkout.session.completed", "livemode":False,
                "data":{"object":{"object":"checkout.session", "id":session.id, "payment_status":"paid",
                "currency":"cny", "client_reference_id":number, "amount_total":27700, "payment_intent":"pi_" + str(index)}}})
            now = str(int(time.time()))
            signature = hmac.new(config.webhook_key.encode(), (now+"."+payload).encode(), hashlib.sha256).hexdigest()
            self.assertEqual(c.post("/api/stripe/events", content=payload).status_code, 400)
            for _ in range(2):
                c.post("/api/stripe/events", content=payload, headers={"stripe-signature":f"t={now},v1={signature}"}).raise_for_status()
            self.assertEqual(c.get("/api/orders/" + number).json()["order"]["status"], "cancelled" if index else "paid")
        with patch("backend.src.payments.stripe.Refund.create", return_value=SimpleNamespace(id="re_1", status="succeeded")):
            reconcile(config)
            reconcile(config)
        self.assertEqual(self.client.get("/api/admin/report", headers=AUTH).json()["refunds"], 27700)

    def test_service_and_review(self):
        c = self.client
        c.post("/api/account/register", json=CREDENTIALS).raise_for_status()
        c.post("/api/tickets", json={"text":"请确认发货时间"}).raise_for_status()
        self.assertEqual(c.get("/api/admin/tickets").status_code, 403)
        c.post("/api/admin/tickets/1", headers=AUTH, json={"text":"明天发货"}).raise_for_status()
        self.assertEqual(c.get("/api/tickets").json()["tickets"][0]["answer"], "明天发货")
        review = {"stars":5, "body":"很满意"}
        self.assertEqual(c.put("/api/reviews/MS-01", json=review).status_code, 403)
        number = self.order()
        path = "/api/orders/" + number
        c.post(path + "/pay").raise_for_status()
        c.post("/api/admin/orders/" + number + "/ship", json=TRACKING, headers=AUTH).raise_for_status()
        c.post(path + "/receive").raise_for_status()
        c.put("/api/reviews/MS-01", json=review).raise_for_status()
        self.assertEqual(c.get("/api/reviews/MS-01").json()["items"], [review])
        self.assertEqual(c.get("/api/tickets").json()["points"], 277)
        stream = c.post("/api/chat", headers={"accept":"application/x-ndjson"}, json={"message":"商品目录"})
        self.assertIn("MS-01", stream.text)

    def test_ontology(self):
        from backend.src.ontology.query import Query, query
        from backend.src.errors import ApiError
        c = self.client
        path = "/api/admin/ontology"
        def post(endpoint, body):
            return c.post(path + endpoint, headers=AUTH, json=body)
        self.assertEqual(c.get(path).status_code, 401)
        number = self.order()
        chain = Query(object="Order",value=number,path=["OrderItem","SKU","Inventory"])
        with connect(self.path) as db:
            self.assertEqual(query(db,chain,customer="other")["total"],0)
            with self.assertRaises(ApiError):
                query(db,Query(object="Customer"),customer="other")
        inventory = post("/query",chain.model_dump()).json()["items"][0]
        self.assertEqual((inventory["available"],inventory["reserved"]),(51,3))
        model = c.get(path,headers=AUTH).json()["model"]
        model["rules"]["maxAdjustment"] = 2
        payload = {"base":0,"model":model}
        post("/publish",payload).raise_for_status()
        self.assertEqual(post("/publish",payload).status_code,409)
        model["objects"]["Order"]["fields"]["delivery"] = "private"
        self.assertEqual(post("/validate",payload).status_code,400)
        action = "/action/stock/MS-01"
        self.assertEqual(post(action,{"version":1,"expected":51,"value":55}).status_code,400)
        update = {"version":1,"expected":51,"value":52}
        post(action,update).raise_for_status()
        self.assertEqual(post(action,update).status_code,409)
        c.post("/api/orders/"+number+"/pay").raise_for_status()
        post("/action/ship/"+number,{"version":1,"tracking":TRACKING}).raise_for_status()
        for topic in ("sales","inventory","returns","crossSell","impact","marketing"):
            post("/report",{"topic":topic,"sku":"MS-01","target":"KB-01"}).raise_for_status()
        self.assertEqual(post("/assistant",{"question":"查看销售"}).json()["rows"][0]["近7天"],26700)

    def test_restore(self):
        c = self.client
        c.post("/api/extensions", json={"kind":"skill", "markdown":SKILL}, headers=AUTH).raise_for_status()
        from backend.src.extensions import Extensions
        c.patch("/api/extensions/skill/summary", json={"enabled":True,"audience":"staff"}, headers=AUTH).raise_for_status()
        self.assertEqual(Extensions(self.path).available(None), [])
        self.assertEqual(len(Extensions(self.path).available({"role":"service"})), 1)
        c.delete("/api/extensions/skill/summary", headers=AUTH).raise_for_status()
        c.post("/api/extensions/history/1", headers=AUTH).raise_for_status()
        self.assertFalse(c.get("/api/extensions", headers=AUTH).json()["extensions"][0]["enabled"])
