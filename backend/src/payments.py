"""Stripe test-mode checkout, durable refund requests and reconciliation."""
import logging

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
import stripe

from .database import connect, utc_now
from .migrations import event
from .errors import ApiError

logger = logging.getLogger(__name__)


def checkout(config, customer, number, host):
    with connect(config.filename) as db:
        row = db.execute("SELECT * FROM orders WHERE order_no=? AND customer_id=?", (number, customer)).fetchone()
        if not row or row["stage"] != "pending_payment" or row["expires"] <= utc_now():
            raise ApiError("订单已过期或无法付款。", 409)
        amount = row["total_cents"]
    url = f"http://{host}:{config.web_port}/#orders"
    try:
        session = stripe.checkout.Session.create(
            api_key=config.stripe_key, idempotency_key="checkout-" + row["id"],
            mode="payment", client_reference_id=number, payment_method_types=["card"],
            success_url=url, cancel_url=url,
            line_items=[{"quantity": 1, "price_data": {"currency": "cny", "unit_amount": amount,
                        "product_data": {"name": number}}}],
        )
    except stripe.StripeError as error:
        raise ApiError("无法创建测试支付，请检查渠道配置。", 502) from error
    with connect(config.filename) as db:
        db.execute("INSERT INTO payments VALUES(?,?,NULL,?,'open',?) ON CONFLICT(order_no) DO NOTHING",
                   (number, session.id, amount, utc_now()))
        saved = db.execute("SELECT session FROM payments WHERE order_no=?", (number,)).fetchone()
        if saved["session"] != session.id:
            raise ApiError("已有支付请求，请刷新订单。", 409)
    return {"url": session.url}


def settle(filename, session):
    if session["payment_status"] != "paid":
        return
    with connect(filename) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT payments.*,orders.stage,orders.expires,orders.id FROM payments
            JOIN orders USING(order_no) WHERE session=?""", (session["id"],)).fetchone()
        if not row or row["state"] != "open":
            return
        number = row["order_no"]
        if session["amount_total"] != row["amount"] or session["currency"] != "cny" or session["client_reference_id"] != number:
            db.execute("UPDATE payments SET state='mismatch' WHERE order_no=?", (number,))
            return
        late = row["stage"] != "pending_payment" or row["expires"] <= utc_now()
        db.execute("UPDATE payments SET intent=?,state=? WHERE order_no=?",
                   (session["payment_intent"], "late" if late else "paid", number))
        db.execute("INSERT INTO ledger VALUES(?,?,?,?,?)", (row["id"], number, row["amount"], "stripe_test", utc_now()))
        if late:
            enqueue(db, "late-" + number, number, row["amount"])
        else:
            db.execute("UPDATE orders SET stage='paid' WHERE order_no=?", (number,))
            event(db, number, "paid")


def enqueue(db, reference, number, amount):
    db.execute("""INSERT INTO refund_jobs(reference,order_no,amount,state,created)
                  VALUES(?,?,?,'queued',?)""", (reference, number, amount, utc_now()))


def process_refund(config, job):
    ref = job["reference"]
    if job["remote"]:
        result = stripe.Refund.retrieve(job["remote"], api_key=config.stripe_key)
    else:
        result = stripe.Refund.create(api_key=config.stripe_key, payment_intent=job["intent"],
                                      amount=job["amount"], idempotency_key=ref)
    with connect(config.filename) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("""UPDATE refund_jobs SET state=?,remote=? WHERE reference=? AND state IN ('queued','pending')""",
                          (result.status, result.id, ref)).rowcount:
            return
        if result.status == "succeeded":
            db.execute("INSERT INTO ledger VALUES(?,?,?,?,?)",
                       (ref, job["order_no"], -job["amount"], "stripe_test", utc_now()))
            event(db, job["order_no"], "arrived")


def reconcile(config):
    with connect(config.filename) as db:
        sessions = db.execute("SELECT session FROM payments WHERE state='open' ORDER BY created").fetchall()
        jobs = db.execute("""SELECT r.*,p.intent FROM refund_jobs r JOIN payments p USING(order_no)
            WHERE r.state IN ('queued','pending') AND attempts<20 ORDER BY r.created LIMIT 50""").fetchall()
    for row in sessions:
        try:
            session = stripe.checkout.Session.retrieve(row["session"], api_key=config.stripe_key)
            if session.status == "expired":
                with connect(config.filename) as db:
                    db.execute("UPDATE payments SET state='expired' WHERE session=? AND state='open'", (session.id,))
            else:
                settle(config.filename, session)
        except stripe.StripeError:
            logger.warning("测试支付查询暂时失败")
    for job in jobs:
        try:
            process_refund(config, job)
        except stripe.StripeError:
            with connect(config.filename) as db:
                db.execute("UPDATE refund_jobs SET attempts=attempts+1 WHERE reference=?", (job["reference"],))


def payment_routes(config):
    router = APIRouter()

    @router.post("/api/stripe/events")
    async def webhook(request: Request):
        try:
            payload = stripe.Webhook.construct_event(await request.body(), request.headers.get("stripe-signature", ""),
                                                     config.webhook_key)
        except (ValueError, stripe.SignatureVerificationError) as error:
            raise ApiError("无法验证渠道事件。") from error
        if payload.type == "checkout.session.completed" and not payload.livemode:
            await run_in_threadpool(settle, config.filename, payload.data.object)
        return {"ok": True}

    return router
