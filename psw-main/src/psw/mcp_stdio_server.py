"""
=====================================================
PSW MCP stdio Server — 本地直连模式
=====================================================

供 MCP 客户端（Claude Desktop / Cursor / Zed / opencode 等）
以 stdio transport 方式直接 spawn 调用。
通过 stdin/stdout 与 AI 客户端通信，共享 tools.py 的 3 个工具
（md_query / md_delete / md_upsert，apiKey 鉴权重构后）。
无需 uvicorn、无需 HTTP 桥接，零网络栈。

启动: python -m psw.mcp_stdio_server
停止: SIGTERM/SIGINT (MCP 客户端退出时自动发送)
"""
import asyncio
import json
import logging
import os
import signal
import sys

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool, CallToolResult

from psw.config import settings
from psw.mcp.tools import MCP_TOOLS, ToolNotFoundError, call_tool

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL_DEFAULT, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

for noisy in ("httpx", "httpcore", "urllib3", "asyncio"):
    logging.getLogger(noisy).setLevel(
        getattr(logging, settings.LOG_LEVEL_HTTPX, logging.WARNING)
    )

logger = logging.getLogger("psw.mcp.stdio")
logger.setLevel(getattr(logging, settings.LOG_LEVEL_STDIO, logging.INFO))

server = Server("psw-mcp-local")


@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """返回 3 个工具的 schema（直接复用 HTTP 模式）。"""
    logger.info("tools/list requested, returning %d tools", len(MCP_TOOLS))
    return [
        Tool(
            name=t["name"],
            description=t["description"],
            inputSchema=t["inputSchema"],
        )
        for t in MCP_TOOLS
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> CallToolResult:
    """调用工具（直接复用 call_tool 分发器）。

    业务/协议错误显式捕获并返回 isError=True 的 CallToolResult，
    满足 MCP 2024-11-05 规范要求。stdio 模式下 SDK 无法表达
    -32602 InvalidParams，未知工具名也以 isError=True 形式返回。
    """
    logger.info("tools/call: %s args=%s", name, list((arguments or {}).keys()))
    try:
        result = await call_tool(name, arguments or {})
        return CallToolResult(
            content=[TextContent(type="text", text=result)],
            isError=False,
        )
    except (ToolNotFoundError, ValueError) as e:
        logger.warning("Tool business/protocol error: %s — %s", name, e)
        return CallToolResult(
            content=[TextContent(
                type="text",
                text=json.dumps({"error": str(e)}, ensure_ascii=False),
            )],
            isError=True,
        )
    except Exception as e:
        logger.exception("Tool internal error: %s", name)
        return CallToolResult(
            content=[TextContent(
                type="text",
                text=json.dumps({"error": f"Internal error: {type(e).__name__}"}, ensure_ascii=False),
            )],
            isError=True,
        )


async def main() -> None:
    """入口：启动 stdio 循环"""
    logger.info("PSW MCP stdio server starting (pid=%d)", os.getpid())
    logger.info("Tools available: %d", len(MCP_TOOLS))

    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def _graceful_exit(sig: int, frame) -> None:
    logger.info("Received signal %s, shutting down", sig)
    sys.exit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, _graceful_exit)
    signal.signal(signal.SIGTERM, _graceful_exit)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down (KeyboardInterrupt)")
        sys.exit(0)
