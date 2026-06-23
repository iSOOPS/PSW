"""
=====================================================
PSW MCP 协议层 + 接口能力模块
=====================================================

mcp/ 是 PSW 项目中所有 MCP（Model Context Protocol）相关代码的稳定容器。
未来新增的 mcp 接口（如 timeline / config）也放在这里，作为 mcp/<name>/ 子包。

当前 mcp/ 顶层（公共 + 跨子模块）:
    server.py           MCP 2024-11-05 协议层：JSON-RPC 2.0 + SSE + 鉴权注入 + TTL/限流
    tools.py            工具注册 + 分发器（跨所有 mcp 子模块）
    llm_controller.py   统一 LLM 客户端（LangChain 抽象 + Token 计量）
    keywords.py         关键词管理（mcp.md 等业务用）
    md/                 MD 文件管理子模块

对外暴露（被 main.py、mcp_stdio_server.py、admin.html 等使用）:
    context_router      FastAPI APIRouter（/api/v1/context/{mcp,sse,tools,...}）
    start_background_tasks  lifespan 启动入口
    MCP_TOOLS           工具 schema 列表
    call_tool           工具调用分发器
    LLMClient / LLMConfig / LLMMessage / LLMResponse  兼容层（OpenCode MCP 客户端用）
"""

from psw.mcp.server import (
    context_router,
    SERVER_NAME,
    SERVER_VERSION,
    MCP_VERSION,
    SESSION_HEADER,
    SSE_SESSION_TTL_SECONDS,
    SSE_SESSION_MAX_COUNT,
    start_background_tasks,
)
from psw.mcp.llm_controller import (
    LLMClient,
    LLMConfig,
    LLMMessage,
    LLMResponse,
    default_llm_client,
    chat_json,
)
from psw.mcp.keywords import (
    KeywordService,
    KeywordController,
    default_keyword_controller,
)
from psw.mcp.tools import (
    MCP_TOOLS,
    AUTH_REQUIRED_TOOLS,
    call_tool,
    TOOL_HANDLERS,
)

__all__ = [
    # 协议层
    "context_router",
    "SERVER_NAME",
    "SERVER_VERSION",
    "MCP_VERSION",
    "SESSION_HEADER",
    "SSE_SESSION_TTL_SECONDS",
    "SSE_SESSION_MAX_COUNT",
    "start_background_tasks",
    # 工具注册
    "MCP_TOOLS",
    "AUTH_REQUIRED_TOOLS",
    "call_tool",
    "TOOL_HANDLERS",
    # LLM
    "LLMClient",
    "LLMConfig",
    "LLMMessage",
    "LLMResponse",
    "default_llm_client",
    "chat_json",
    # 关键词
    "KeywordService",
    "KeywordController",
    "default_keyword_controller",
]
