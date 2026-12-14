import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Annotated, Literal
from uuid import uuid4
from weakref import WeakValueDictionary

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from .ontology.routes import routes as ontology_routes
from .accounts import identify, authorized, audit, account_routes
from .migrations import expire
from .payments import reconcile, payment_routes
from .database import connect, initialize
from .catalog import Catalog
from .demo import ORDER_NUMBER, demo_reply
from .dsh import dsh_reply
from .errors import ApiError
from .extensions import Extensions, parse_installation, summary
from .mcp import probe_mcp, resolve_mcp
from .orders import OrderError, Orders
from .settings import Config, read_config
from .storefront import store_routes

LOCAL_HOST = re.compile(r"(127\.0\.0\.1|localhost)(:\d+)?", re.IGNORECASE)
BODY_LIMIT = 192 * 1024
logger = logging.getLogger(__name__)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class Chat(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    history: Annotated[list[Message], Field(max_length=10)] = Field(default_factory=list)


class Enable(BaseModel):
    audience: Literal["all", "member", "staff"] | None = None
    enabled: bool = Field(strict=True)


async def read_json(request: Request, *, missing_content_status: int = 415) -> object:
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type != "application/json":
        raise ApiError("请使用 application/json。", missing_content_status)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > BODY_LIMIT:
            raise ApiError("请求体过大。", 413)
        data.extend(chunk)
    try:
        return json.loads(data) if data else {}
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ApiError("请求格式有误。") from error


def create_app(config: Config | None = None) -> FastAPI:
    config = config or read_config()
    def orders(request: Request) -> Orders:
        return Orders(config.filename, request.state.customer)

    catalog_store = Catalog(config.filename)
    extensions = Extensions(config.filename)
    locks = WeakValueDictionary()
    capacity = asyncio.Semaphore(4)

    async def sweep(operation, argument):
        while True:
            await asyncio.sleep(30)
            try:
                await run_in_threadpool(operation, argument)
            except Exception:
                logger.exception("后台任务执行失败 %s", operation.__name__)


    probe_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        initialize(config.filename)
        expire(config.filename)
        tasks = [asyncio.create_task(sweep(expire, config.filename))]
        if config.stripe_key:
            tasks.append(asyncio.create_task(sweep(reconcile, config)))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        cookie = request.cookies.get("dsh_customer", "")
        new_customer = not re.fullmatch(r"[a-f0-9]{32}", cookie)
        request.state.customer = uuid4().hex if new_customer else cookie
        path = request.url.path
        request.state.user = await run_in_threadpool(identify, config.filename, request) if request.cookies.get("session") else None
        user = request.state.user
        admin = path.startswith(("/api/admin/", "/api/extensions"))
        if not LOCAL_HOST.fullmatch(host) or (origin and origin not in {f"http://{host}", f"https://{host}"}):
            response = JSONResponse({"error": "商城仅接受本机同源请求。"}, status_code=403)
        else:
            root = (not config.admin_token and not user) or (bool(config.admin_token) and compare_digest(
                request.headers.get("x-store-admin", "").encode(), config.admin_token.encode()))
            role = "admin" if root else user["role"] if user else "customer"
            if admin and not authorized(role, path, request.method):
                response = JSONResponse({"error": "需要相应的员工权限。"}, status_code=403 if user else 401)
            else:
                response = await call_next(request)
            if admin and request.method != "GET":
                actor = user["login"] if user else "local" if root else "guest"
                await run_in_threadpool(audit, config.filename, actor, request.method + " " + path, response.status_code)
            if new_customer and not user and not path.startswith("/api/account/"):
                response.set_cookie("dsh_customer", request.state.customer, max_age=60 * 60 * 24 * 180,
                                    httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, _error: RequestValidationError):
        return JSONResponse({"error": "请检查填写的格式、长度及数值范围。"}, status_code=422)

    @app.exception_handler(ApiError)
    async def error_response(_request: Request, error: ApiError):
        return JSONResponse({"error": str(error)}, status_code=error.status)

    @app.exception_handler(OrderError)
    async def stock_error(_request: Request, error: OrderError):
        return JSONResponse({"error": str(error)}, status_code=409)

    @app.exception_handler(404)
    async def missing_route(_request: Request, _error: Exception):
        return JSONResponse({"error": "接口不存在。"}, status_code=404)

    @app.get("/api/health")
    def health(request: Request):
        return {"mode": config.mode, "model": config.model if config.mode == "dsh" else None,
                "stripe": bool(config.stripe_key), "user": request.state.user, "adminProtected": bool(config.admin_token)}

    @app.get("/api/ready")
    def ready():
        with connect(config.filename) as db:
            db.execute("SELECT id FROM orders LIMIT 1")
        return {"ready": True}

    @app.get("/api/catalog")
    def catalog():
        return {"items": catalog_store.list()}

    @app.get("/api/orders")
    def recent_orders(request: Request):
        return {"orders": orders(request).recent()}

    @app.get("/api/orders/{order_no}")
    def get_order(order_no: str, request: Request):
        order = orders(request).get(order_no) if ORDER_NUMBER.fullmatch(order_no) else None
        if not order:
            raise ApiError("未找到已确认订单。", 404)
        return {"order": order}

    @app.post("/api/chat")
    async def chat(request: Request):
        payload = await read_json(request, missing_content_status=400)
        try:
            incoming = Chat.model_validate(payload)
        except ValidationError as error:
            raise ApiError("消息须为 1–2000 字，历史消息最多 10 条。") from error
        if "application/x-ndjson" not in request.headers.get("accept", ""):
            return await respond(request, incoming)

        async def stream():
            loop = asyncio.get_running_loop()
            updates = asyncio.Queue()

            def notify(notification):
                entry = notification.payload.get("event") or {}
                status = {"turn/start": "正在分析需求", "step/start": "正在查询与整理信息",
                          "assistant/message": "正在生成回复"}.get(entry.get("type"))
                if status:
                    loop.call_soon_threadsafe(updates.put_nowait, {"status": status})

            async def run():
                try:
                    result = await respond(request, incoming, notify)
                    await updates.put({"result": result})
                except ApiError as error:
                    await updates.put({"error": str(error)})
                finally:
                    await updates.put(None)

            task = asyncio.create_task(run())
            try:
                yield json.dumps({"status": "正在连接导购"}) + "\n"
                while (update := await updates.get()) is not None:
                    yield json.dumps(update, ensure_ascii=False) + "\n"
            finally:
                await asyncio.shield(task)

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    async def respond(request, incoming, notify=None):
        chat_lock = locks.setdefault(request.state.customer, asyncio.Lock())
        if chat_lock.locked():
            raise ApiError("助手正在处理上一条消息，请稍后重试。", 429)

        async with chat_lock, capacity:
            turn_id = str(uuid4())
            history = [item.model_dump() for item in incoming.history]
            customer_orders = orders(request)
            try:
                if config.mode == "dsh":
                    response = await run_in_threadpool(
                        dsh_reply, incoming.message, history, turn_id, config, extensions.available(request.state.user),
                        request.state.customer, notify,
                    )
                else:
                    response = {"reply": demo_reply(incoming.message, history, turn_id, customer_orders), "warnings": []}
                result = {**response, "draft": customer_orders.draft(turn_id)}
                result["products"] = [p["sku"] for p in catalog_store.list()
                                      if p["sku"] in response["reply"] or p["name"] in response["reply"]][:4]
                if request.state.user:
                    with connect(config.filename) as db:
                        db.execute("INSERT INTO conversations(customer,message,answer) VALUES(?,?,?)",
                                   (request.state.customer, incoming.message, json.dumps(result, ensure_ascii=False)))
                        db.execute("""DELETE FROM conversations WHERE customer=? AND id NOT IN
                            (SELECT id FROM conversations WHERE customer=? ORDER BY id DESC LIMIT 50)""",
                                   (request.state.customer, request.state.customer))
                return result
            except TimeoutError as error:
                raise ApiError("DSH 响应超时，请重试。", 504) from error
            except Exception as error:
                logger.warning("对话运行失败 (%s)", type(error).__name__)
                raise ApiError("助手暂时无法回复，请检查服务配置或稍后重试。", 502) from error

    @app.get("/api/history")
    def history(request: Request):
        with connect(config.filename) as db:
            messages = []
            for row in db.execute("SELECT * FROM conversations WHERE customer=? ORDER BY id", (request.state.customer,)):
                answer = json.loads(row["answer"])
                if answer["draft"] and not orders(request).draft(answer["draft"]["id"]):
                    answer["draft"] = None
                messages.extend([{"role": "user", "content": row["message"], "id": str(row["id"]) + "u"},
                                 {"role": "assistant", "content": answer["reply"], "id": str(row["id"]), **answer}])
            return {"messages": messages}

    @app.delete("/api/history")
    def clear(request: Request):
        with connect(config.filename) as db:
            db.execute("DELETE FROM conversations WHERE customer=?", (request.state.customer,))
        return {"ok": True}

    @app.get("/api/extensions/history")
    def versions():
        return {"versions": extensions.history()}

    @app.post("/api/extensions/history/{version}")
    def restore(version: int):
        extensions.restore(version)
        return {"ok": True}

    @app.get("/api/extensions")
    def list_extensions():
        return {"extensions": [summary(entry) for entry in extensions.list()]}

    @app.post("/api/extensions", status_code=201)
    async def install_extension(request: Request):
        entry = extensions.install(*parse_installation(await read_json(request)))
        return {"extension": summary(entry)}

    @app.patch("/api/extensions/{kind}/{name}")
    async def toggle_extension(kind: str, name: str, request: Request):
        payload = await read_json(request)
        try:
            change = Enable.model_validate(payload)
        except ValidationError as error:
            raise ApiError("请提供扩展的启用状态。") from error
        entry = extensions.get(kind, name)
        if change.enabled and kind == "mcp":
            resolve_mcp(entry, config.filename.parent)
        return {"extension": summary(extensions.set_enabled(kind, name, change.enabled, change.audience))}

    @app.delete("/api/extensions/{kind}/{name}", status_code=204)
    def uninstall_extension(kind: str, name: str):
        extensions.remove(kind, name)
        return Response(status_code=204)

    @app.post("/api/extensions/mcp/{name}/test")
    async def test_connection(name: str, request: Request):
        await read_json(request)
        if probe_lock.locked():
            raise ApiError("正在测试另一条连接。", 429)
        async with probe_lock:
            entry = extensions.get("mcp", name)
            return await probe_mcp(resolve_mcp(entry, config.filename.parent))

    if config.stripe_key:
        app.include_router(payment_routes(config))
    app.include_router(ontology_routes(config))
    app.include_router(account_routes(config.filename))
    app.include_router(store_routes(config, read_json))
    return app
