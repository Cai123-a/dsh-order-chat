import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from .database import initialize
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
    chat_lock = asyncio.Lock()
    probe_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        initialize(config.filename)
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        cookie = request.cookies.get("dsh_customer", "")
        new_customer = not re.fullmatch(r"[a-f0-9]{32}", cookie)
        request.state.customer = uuid4().hex if new_customer else cookie
        path = request.url.path
        admin = path.startswith(("/api/admin/", "/api/extensions"))
        if not LOCAL_HOST.fullmatch(host) or (origin and origin not in {f"http://{host}", f"https://{host}"}):
            response = JSONResponse({"error": "商城仅接受本机同源请求。"}, status_code=403)
        elif admin and config.admin_token and not compare_digest(
            request.headers.get("x-store-admin", "").encode(), config.admin_token.encode()
        ):
            response = JSONResponse({"error": "请输入正确的商城管理口令。"}, status_code=401)
        else:
            response = await call_next(request)
            if new_customer:
                response.set_cookie("dsh_customer", request.state.customer, max_age=60 * 60 * 24 * 180,
                                    httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        return response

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
    def health():
        return {"mode": config.mode, "model": config.model if config.mode == "dsh" else None,
                "adminProtected": bool(config.admin_token)}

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
        if chat_lock.locked():
            raise ApiError("助手正在处理上一条消息，请稍后重试。", 429)

        async with chat_lock:
            turn_id = str(uuid4())
            history = [item.model_dump() for item in incoming.history]
            customer_orders = orders(request)
            try:
                if config.mode == "dsh":
                    response = await run_in_threadpool(
                        dsh_reply, incoming.message, history, turn_id, config, extensions.list(enabled_only=True),
                        request.state.customer,
                    )
                else:
                    response = {"reply": demo_reply(incoming.message, history, turn_id, customer_orders), "warnings": []}
                return {**response, "draft": customer_orders.draft(turn_id)}
            except TimeoutError as error:
                raise ApiError("DSH 响应超时，请重试。", 504) from error
            except Exception as error:
                logger.warning("对话运行失败 (%s)", type(error).__name__)
                raise ApiError("助手暂时无法回复，请检查服务配置或稍后重试。", 502) from error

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
        return {"extension": summary(extensions.set_enabled(kind, name, change.enabled))}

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

    app.include_router(store_routes(config, read_json))
    return app
