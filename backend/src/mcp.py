import os
import re
from contextlib import AsyncExitStack
from pathlib import Path

import anyio
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from .errors import ApiError

ENV_REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def resolve_mcp(extension: dict, default_cwd: Path) -> dict:
    def replace(match: re.Match) -> str:
        name = match[1]
        if name.upper() in {"STORE_POSTGRES_DSN", "STRIPE_TEST_KEY", "STRIPE_WEBHOOK_SECRET",
                            "STORE_ADMIN_TOKEN", "DEEPSEEK_API_KEY", "ORDER_CHAT_PG"}:
            raise ApiError("扩展须使用独立凭据。", 403)
        value = os.environ.get(name)
        if value is None:
            raise ApiError(f"缺少后端环境变量 {name}。", 422)
        if len(value) > 2048 or any(char in value for char in "\0\r\n"):
            raise ApiError(f"后端环境变量 {name} 无法用于 MCP 配置。", 422)
        return value

    config = extension["config"].copy()
    if config["transport"] == "stdio":
        config.setdefault("cwd", str(default_cwd))
        field = "env"
    else:
        field = "headers"
    config[field] = {key: ENV_REFERENCE.sub(replace, value) for key, value in config.get(field, {}).items()}
    return config


async def probe_mcp(config: dict) -> dict:
    connected = False
    tools = []
    try:
        with anyio.fail_after(8):
            async with AsyncExitStack() as stack:
                if config["transport"] == "stdio":
                    streams = await stack.enter_async_context(stdio_client(StdioServerParameters(
                        command=config["command"], args=config.get("args", []), cwd=config["cwd"], env=config["env"],
                    )))
                else:
                    client = await stack.enter_async_context(httpx.AsyncClient(headers=config["headers"]))
                    streams = await stack.enter_async_context(streamable_http_client(config["url"], http_client=client))
                session = await stack.enter_async_context(ClientSession(streams[0], streams[1]))
                server = await session.initialize()
                connected = True
                cursor = None
                if server.capabilities.tools is not None:
                    for _ in range(16):
                        page = await session.list_tools(cursor=cursor)
                        tools.extend(tool.name for tool in page.tools[:51 - len(tools)])
                        cursor = page.nextCursor
                        if len(tools) > 50 or cursor is None:
                            break
    except Exception as error:
        message = "已连接，但读取工具列表失败。" if connected else "无法连接到 MCP 服务，请检查连接参数。"
        raise ApiError(message, 502) from error
    return {"tools": tools[:50], "truncated": len(tools) > 50 or cursor is not None}
