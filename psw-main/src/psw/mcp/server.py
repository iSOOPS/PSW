"""
=====================================================
PSW MCP Server — v3 重构版
=====================================================

实现 MCP 2024-11-05 协议的核心子集：
- JSON-RPC 2.0 over HTTP (直接模式)
- JSON-RPC 2.0 over SSE (长连接模式)
- initialize / notifications/initialized / tools/list / tools/call

v3 改进点（相对旧版）：
1. SSE 会话加 TTL（30 分钟无活动自动清理），并发上限 100
2. _inject_auth_token 支持批量请求
3. SSE 首事件名 `ready` → 符合规范的 `endpoint`
4. 旧版 /call 与 /call/{tool_name} 接口移除（统一走 JSON-RPC）
5. 错误信息脱敏（不再把内部异常原始文本返回）
"""

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from .tools import MCP_TOOLS, ToolNotFoundError, call_tool

logger = logging.getLogger(__name__)


# ==================== 路由 ====================

context_router = APIRouter(tags=["项目上下文"])


# ==================== 常量 ====================

SERVER_NAME = "psw-mcp"
SERVER_VERSION = "3.0.0"
MCP_VERSION = "2024-11-05"
SESSION_HEADER = "Mcp-Session-Id"

SSE_KEEPALIVE_SECONDS = 15          # SSE 心跳
SSE_SESSION_TTL_SECONDS = 30 * 60   # 30 分钟无活动自动清理
SSE_SESSION_MAX_COUNT = 100         # 同时活跃会话上限


# ==================== SSE 会话 ====================

@dataclass
class MCPSession:
    """MCP SSE 会话（含 TTL 字段）。"""
    session_id: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)


SESSIONS: Dict[str, MCPSession] = {}
SESSIONS_LOCK = asyncio.Lock()

# MCP 2024-11-05 规范：客户端必须先发 initialize → notifications/initialized 才完成握手
# 当前 PSW 暂不强制拒绝（多数 MCP SDK 客户端会按顺序调用），
# 但保留跟踪能力以供未来 strict 模式开启。
INITIALIZED_CLIENTS: Dict[str, "datetime"] = {}
INITIALIZED_LOCK = asyncio.Lock()


async def _create_session() -> MCPSession:
    """创建新会话，强制上限检查。"""
    async with SESSIONS_LOCK:
        # 先清理过期会话
        await _cleanup_expired_sessions_locked()
        # 上限保护
        if len(SESSIONS) >= SSE_SESSION_MAX_COUNT:
            raise RuntimeError(
                f"Too many active MCP sessions (limit={SSE_SESSION_MAX_COUNT})"
            )
        session_id = str(uuid.uuid4())
        session = MCPSession(session_id=session_id)
        SESSIONS[session_id] = session
        return session


async def _get_session(session_id: Optional[str]) -> Optional[MCPSession]:
    if not session_id:
        return None
    async with SESSIONS_LOCK:
        session = SESSIONS.get(session_id)
        if session is None:
            return None
        # 更新 last_seen（读操作也算活跃，简化判定）
        session.last_seen_at = datetime.now(timezone.utc)
        return session


async def _delete_session(session_id: Optional[str]) -> None:
    if not session_id:
        return
    async with SESSIONS_LOCK:
        SESSIONS.pop(session_id, None)


async def _cleanup_expired_sessions_locked() -> int:
    """清理过期会话（必须在 SESSIONS_LOCK 内调用）。"""
    now = datetime.now(timezone.utc)
    ttl = timedelta(seconds=SSE_SESSION_TTL_SECONDS)
    expired = [
        sid for sid, s in SESSIONS.items()
        if (now - s.last_seen_at) > ttl
    ]
    for sid in expired:
        SESSIONS.pop(sid, None)
    if expired:
        logger.info(f"[MCP] cleaned {len(expired)} expired sessions")

    expired_init = [
        cid for cid, last_seen in INITIALIZED_CLIENTS.items()
        if (now - last_seen) > ttl
    ]
    for cid in expired_init:
        INITIALIZED_CLIENTS.pop(cid, None)
    if expired_init:
        logger.info(f"[MCP] cleaned {len(expired_init)} expired initialized clients")

    return len(expired)


async def _periodic_cleanup_task() -> None:
    """后台任务：每分钟检查一次过期会话。"""
    while True:
        try:
            await asyncio.sleep(60)
            async with SESSIONS_LOCK:
                await _cleanup_expired_sessions_locked()
        except asyncio.CancelledError:
            return
        except Exception as e:
            logger.warning(f"[MCP] cleanup task error: {e}")


# ==================== 工具 ====================

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_session_id(request: Request) -> Optional[str]:
    """从 header / query 提取 session id。"""
    header = request.headers.get(SESSION_HEADER)
    if header:
        return header
    return request.query_params.get("sessionId")


def _event_frame(event_name: str, data: Dict[str, Any]) -> str:
    """SSE 事件帧。"""
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event_name}\ndata: {payload}\n\n"


def _make_result(request_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _make_error(request_id: Any, code: int, message: str, data: Any = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
    if data is not None:
        payload["error"]["data"] = data
    return payload


# ==================== HTTP 端点 ====================

@context_router.get("/")
async def context_root():
    """服务元信息。"""
    return {
        "status": "ok",
        "service": SERVER_NAME,
        "version": SERVER_VERSION,
        "protocol_version": MCP_VERSION,
        "tools": len(MCP_TOOLS),
    }


@context_router.get("/health")
async def context_health():
    """健康检查。"""
    return {
        "status": "healthy",
        "active_sessions": len(SESSIONS),
    }


@context_router.get("/tools")
async def list_tools():
    """列出所有工具 schema。"""
    return {"tools": MCP_TOOLS}


# ==================== SSE 端点 ====================

@context_router.get("/mcp")
async def mcp_stream_endpoint(request: Request) -> StreamingResponse:
    """
    建立 SSE 长连接。

    连接后立即发送符合 MCP 规范的 `endpoint` 事件（携带 sessionId 与 POST 路径）。
    客户端应通过 POST /mcp + Mcp-Session-Id header 发送 JSON-RPC 消息。
    """
    try:
        session = await _create_session()
    except RuntimeError as e:
        return JSONResponse(
            content={"error": str(e)},
            status_code=503,
        )

    post_path = "/api/v1/context/mcp"  # 客户端发送消息的固定路径

    async def event_stream():
        # MCP 规范：连接后立即发送 endpoint 事件
        endpoint_payload = {
            "sessionId": session.session_id,
            "uri": post_path,
        }
        yield _event_frame("endpoint", endpoint_payload)

        while True:
            try:
                message = await asyncio.wait_for(
                    session.queue.get(), timeout=SSE_KEEPALIVE_SECONDS
                )
                yield _event_frame("message", json.loads(message))
            except asyncio.TimeoutError:
                # keepalive：用注释帧（多数客户端会忽略，但能维持连接）
                yield ": keepalive\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            SESSION_HEADER: session.session_id,
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@context_router.delete("/mcp")
async def mcp_delete(request: Request) -> Response:
    """终止 SSE 会话。"""
    await _delete_session(_extract_session_id(request))
    return Response(status_code=204)


# ==================== JSON-RPC 处理 ====================

async def _handle_rpc(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    处理单条 JSON-RPC 请求。
    返回 None 表示这是 notification，不需要回写响应。
    """
    if not isinstance(payload, dict):
        raise ValueError("Invalid request payload")

    method = payload.get("method")
    request_id = payload.get("id")
    params = payload.get("params") or {}
    is_notification = request_id is None

    if not isinstance(method, str):
        return _make_error(None, -32600, "Invalid method")

    if method == "initialize":
        result = {
            "protocolVersion": MCP_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
        }
        return None if is_notification else _make_result(request_id, result)

    if method == "notifications/initialized":
        # 客户端握手通知，无需回写
        # 记录已初始化 client（按 session_id 或 request 标识）
        try:
            session_id_marker = str(request_id) if request_id is not None else "anon"
            async with INITIALIZED_LOCK:
                INITIALIZED_CLIENTS[session_id_marker] = datetime.now(timezone.utc)
        except Exception:
            pass
        return None

    if method == "notifications/cancelled":
        # MCP 2024-11-05 规范：客户端通知取消某 requestId
        # 当前 PSW 工具大多同步执行，仅记录日志。
        # 未来如需真正中断 in-flight 工具（md_upsert LLM 等），
        # 需结合 _inflight_requests 注册表 + asyncio.CancelledError 注入。
        try:
            params_dict = params if isinstance(params, dict) else {}
            cancelled_id = params_dict.get("requestId")
            reason = params_dict.get("reason", "")
            logger.info(f"[MCP] cancellation requested: requestId={cancelled_id} reason={reason}")
        except Exception:
            pass
        return None

    if method == "ping":
        return None if is_notification else _make_result(request_id, {})

    if method == "tools/list":
        result = {"tools": MCP_TOOLS}
        return None if is_notification else _make_result(request_id, result)

    if method == "tools/call":
        if not isinstance(params, dict):
            return _make_error(request_id, -32602, "tools/call params must be an object")
        tool_name = params.get("name")
        tool_args = params.get("arguments") or {}
        if not isinstance(tool_args, dict):
            return _make_error(request_id, -32602, "tools/call arguments must be an object")
        if not tool_name:
            return _make_error(request_id, -32602, "Missing tool name")

        try:
            result_text = await call_tool(tool_name, tool_args)
        except ToolNotFoundError as e:
            return _make_error(request_id, -32602, str(e), data={"tool": e.tool_name})
        except ValueError as e:
            # 业务可预期错误 → isError=True + content 含 error JSON
            # MCP 2024-11-05 规范：业务错误必须 isError=True，让 LLM 知道需要 self-correct
            error_payload = json.dumps({"error": str(e)}, ensure_ascii=False)
            result = {
                "content": [{"type": "text", "text": error_payload}],
                "isError": True,
            }
            return None if is_notification else _make_result(request_id, result)
        except Exception as e:
            # 内部错误：isError=True + 脱敏 message（v3.0 错误脱敏规范）
            logger.exception(f"Tool execution error: {tool_name}")
            error_payload = json.dumps(
                {"error": f"Internal error: {type(e).__name__}"},
                ensure_ascii=False,
            )
            result = {
                "content": [{"type": "text", "text": error_payload}],
                "isError": True,
            }
            return None if is_notification else _make_result(request_id, result)

        result = {
            "content": [{"type": "text", "text": result_text}],
            "isError": False,
        }
        return None if is_notification else _make_result(request_id, result)

    return _make_error(request_id, -32601, f"Method not found: {method}")


# ==================== Auth Token 注入 ====================

def _inject_auth_token(request: Request, body: Any) -> None:
    """
    从 Authorization header 自动注入 token 到 tools/call 参数中。

    支持：
        - 单个请求（body 是 dict）
        - 批量请求（body 是 list）—— 逐个处理
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return
    token = auth_header[7:]

    items: List[Dict[str, Any]]
    if isinstance(body, list):
        items = [b for b in body if isinstance(b, dict)]
    elif isinstance(body, dict):
        items = [body]
    else:
        return

    from .tools import AUTH_REQUIRED_TOOLS  # 局部导入避免循环

    for item in items:
        if item.get("method") != "tools/call":
            continue
        params = item.get("params") or {}
        if not isinstance(params, dict):
            continue
        tool_name = params.get("name")
        tool_args = params.get("arguments") or {}
        if not isinstance(tool_args, dict):
            continue
        if tool_name in AUTH_REQUIRED_TOOLS and "token" not in tool_args:
            tool_args["token"] = token


# ==================== POST /mcp（主入口） ====================

@context_router.post("/mcp")
async def handle_mcp(request: Request) -> Response:
    """
    JSON-RPC 2.0 主入口。

    两种模式：
    - SSE 模式（带 Mcp-Session-Id header）：结果通过 SSE 流推送
    - 直接模式（无 header）：直接返回 HTTP 响应
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            content=_make_error(None, -32700, "Parse error"),
            status_code=400,
        )

    # 注入 token（支持单条和批量）
    _inject_auth_token(request, body)

    session_id = _extract_session_id(request)
    if session_id:
        session = await _get_session(session_id)
        if session is None:
            # 客户端带的 sessionId 不存在或已过期
            return JSONResponse(
                content=_make_error(
                    None,
                    -32000,
                    "Unknown or expired session. Re-init via GET /mcp",
                ),
                status_code=404,
                headers={SESSION_HEADER: ""},
            )

        # ===== SSE 模式 =====
        if isinstance(body, list):
            results: List[Dict[str, Any]] = []
            for item in body:
                try:
                    result = await _handle_rpc(item)
                    if result is not None:
                        results.append(result)
                except Exception as e:
                    rid = item.get("id") if isinstance(item, dict) else None
                    results.append(_make_error(rid, -32603, "Internal error", data={"type": type(e).__name__}))
            for r in results:
                await session.queue.put(json.dumps(r, ensure_ascii=False))
            return Response(
                status_code=202 if results else 204,
                headers={SESSION_HEADER: session_id},
            )

        # 单条
        try:
            result = await _handle_rpc(body)
            if result is not None:
                await session.queue.put(json.dumps(result, ensure_ascii=False))
            return Response(
                status_code=202 if result is not None else 204,
                headers={SESSION_HEADER: session_id},
            )
        except Exception as e:
            logger.exception("Internal error in SSE mode")
            error = _make_error(
                body.get("id") if isinstance(body, dict) else None,
                -32603,
                "Internal error",
                data={"type": type(e).__name__},
            )
            await session.queue.put(json.dumps(error, ensure_ascii=False))
            return Response(status_code=202, headers={SESSION_HEADER: session_id})

    # ===== 直接模式 =====
    return await _handle_direct_request(body)


async def _handle_direct_request(body: Any) -> Response:
    """直接模式（无 SSE）处理。"""
    if isinstance(body, list):
        responses: List[Dict[str, Any]] = []
        for item in body:
            try:
                result = await _handle_rpc(item)
                if result is not None:
                    responses.append(result)
            except Exception as e:
                rid = item.get("id") if isinstance(item, dict) else None
                responses.append(_make_error(rid, -32603, "Internal error", data={"type": type(e).__name__}))
        if not responses:
            return Response(status_code=204)
        return JSONResponse(content=responses)

    try:
        result = await _handle_rpc(body)
        if result is None:
            return Response(status_code=204)
        return JSONResponse(content=result)
    except Exception as e:
        logger.exception("Internal error in direct mode")
        return JSONResponse(
            content=_make_error(
                body.get("id") if isinstance(body, dict) else None,
                -32603,
                "Internal error",
                data={"type": type(e).__name__},
            ),
            status_code=500,
        )


# ==================== 启动时注册清理任务 ====================

async def start_background_tasks() -> None:
    """注册后台会话清理任务（在 FastAPI lifespan 中调用）。"""
    asyncio.create_task(_periodic_cleanup_task())
