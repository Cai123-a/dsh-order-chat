import hashlib
import json
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from .database import connect, utc_now
from .errors import ApiError

ROLES = {
    "operator": {"products", "inventory", "coupons"},
    "warehouse": {"orders", "inventory"},
    "service": {"orders", "after-sales", "tickets"},
    "finance": {"report"},
}


def digest(value, salt):
    return hashlib.scrypt(value.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def identify(filename, request):
    with connect(filename) as db:
        row = db.execute("""SELECT m.id,login,role,address FROM sessions s JOIN members m ON m.id=s.member
            WHERE token=? AND expires>?""", (fingerprint(request.cookies.get("session", "")), int(time.time()))).fetchone()
        if row:
            request.state.customer = row["id"]
            return {"login": row["login"], "role": row["role"], "address": json.loads(row["address"] or "null")}


def authorized(role, path, method):
    if role == "admin":
        return True
    area = path.split("/")[3] if path.startswith("/api/admin/") else "extensions"
    if area == "orders" and method != "GET":
        return role == "warehouse"
    return area in ROLES.get(role, set())


def audit(filename, actor, operation, status):
    with connect(filename) as db:
        db.execute("INSERT INTO audit(actor,operation,status,created) VALUES(?,?,?,?)",
                   (actor, operation, status, utc_now()))


class Credentials(BaseModel):
    login: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")
    password: str = Field(min_length=10, max_length=128)


class TicketText(BaseModel):
    text: str = Field(min_length=2, max_length=500)


class Grant(BaseModel):
    role: Literal["customer", "operator", "warehouse", "service", "finance", "admin"]


def account_routes(filename):
    router = APIRouter(prefix="/api")

    @router.post("/account/logout")
    def logout(request: Request, response: Response):
        with connect(filename) as db:
            db.execute("DELETE FROM sessions WHERE token=?", (fingerprint(request.cookies.get("session", "")),))
        response.delete_cookie("session")
        response.delete_cookie("dsh_customer")
        return {"ok": True}

    @router.post("/account/{action}")
    def sign_in(action: Literal["login", "register"], data: Credentials, request: Request, response: Response):
        if request.state.user:
            raise ApiError("请先退出当前账号。", 409)
        login = data.login.lower()
        with connect(filename) as db:
            member = db.execute("SELECT * FROM members WHERE login=?", (login,)).fetchone()
            uid = member["id"] if member else "user-" + secrets.token_hex(16)
            hashed = digest(data.password, uid[5:])
            db.execute("BEGIN IMMEDIATE")
            if action == "register":
                if not db.execute("INSERT INTO members(id,login,digest) VALUES(?,?,?) ON CONFLICT(login) DO NOTHING",
                                  (uid, login, hashed)).rowcount:
                    raise ApiError("账号已注册。", 409)
            elif not member or not secrets.compare_digest(hashed, member["digest"]):
                raise ApiError("账号或密码错误。", 401)
            guest = request.state.customer
            db.execute("""INSERT INTO cart_items SELECT ?,sku,quantity FROM cart_items WHERE customer_id=?
                ON CONFLICT(customer_id,sku) DO UPDATE SET quantity=min(99,cart_items.quantity+excluded.quantity)""",
                       (uid, guest))
            if db.execute("SELECT count(*) AS n FROM cart_items WHERE customer_id=?", (uid,)).fetchone()["n"] > 40:
                raise ApiError("合并后购物车超过 40 种商品，请先精简购物车。", 409)
            db.execute("DELETE FROM cart_items WHERE customer_id=?", (guest,))
            db.execute("""UPDATE orders SET checkout_key=NULL WHERE customer_id=? AND checkout_key IN
                (SELECT checkout_key FROM orders WHERE customer_id=?)""", (guest, uid))
            db.execute("UPDATE orders SET customer_id=? WHERE customer_id=?", (uid, guest))
            db.execute("""INSERT INTO reviews SELECT ?,sku,stars,body FROM reviews WHERE customer=?
                          ON CONFLICT(customer,sku) DO NOTHING""", (uid, guest))
            db.execute("DELETE FROM reviews WHERE customer=?", (guest,))
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (fingerprint(token), uid, now + 86400))
        response.set_cookie("session", token, httponly=True, samesite="strict", max_age=86400)
        response.delete_cookie("dsh_customer")
        return {"ok": True}

    @router.get("/tickets")
    def inbox(request: Request):
        with connect(filename) as db:
            rows = db.execute("""SELECT id,question,answer,created FROM tickets WHERE customer=?
                ORDER BY id DESC LIMIT 50""", (request.state.customer,))
            points = db.execute("""SELECT coalesce(sum(total_cents - coalesce(
                (SELECT sum(refund_cents) FROM after_sales WHERE order_id=orders.id),0)),0) AS net
                FROM orders WHERE customer_id=? AND stage='completed'""", (request.state.customer,)).fetchone()
            return {"tickets": [dict(r) for r in rows], "points": int(points["net"]) // 100}

    @router.post("/tickets")
    def ask(request: Request, data: TicketText):
        if not request.state.user:
            raise ApiError("请登录后提交工单。", 401)
        with connect(filename) as db:
            db.execute("INSERT INTO tickets(customer,question,created) VALUES(?,?,?)",
                       (request.state.customer, data.text, utc_now()))
        return {"ok": True}

    @router.get("/admin/tickets")
    def queue():
        with connect(filename) as db:
            return {"tickets": [dict(r) for r in db.execute("""SELECT id,question,answer,created
                FROM tickets ORDER BY CASE WHEN answer IS NULL THEN 0 ELSE 1 END, id LIMIT 100""")]}

    @router.post("/admin/tickets/{number}")
    def answer(number: int, data: TicketText):
        with connect(filename) as db:
            if not db.execute("UPDATE tickets SET answer=? WHERE id=? AND answer IS NULL", (data.text, number)).rowcount:
                raise ApiError("该工单已处理或不存在。", 409)
        return {"ok": True}

    @router.get("/admin/team")
    def team():
        with connect(filename) as db:
            return {"members": [dict(r) for r in db.execute("SELECT login,role FROM members ORDER BY login")],
                    "audit": [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 50")]}

    @router.put("/admin/team/{login}")
    def grant(login: str, data: Grant, request: Request):
        if request.state.user and request.state.user["login"] == login:
            raise ApiError("请由其他管理员调整你的权限。")
        with connect(filename) as db:
            if not db.execute("UPDATE members SET role=? WHERE login=?", (data.role, login)).rowcount:
                raise ApiError("找不到账号。", 404)
            db.execute("DELETE FROM sessions WHERE member=(SELECT id FROM members WHERE login=?)", (login,))
        return {"ok": True}

    return router
