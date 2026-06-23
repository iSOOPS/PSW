"""
测试 MCP server.py 的 JSON-RPC 协议层。
不依赖 Silverbullet / Repository，纯协议测试。
"""

import json
import pytest
from fastapi.testclient import TestClient

from psw.mcp import server as mcp_server


# 关键：屏蔽银子弹初始化（避免测试时连真实 SB）
@pytest.fixture(autouse=True)
def _patch_silverbullet_init(monkeypatch):
    """把 SilverbulletService.get_instance().ping 改为不连网络。"""
    try:
        from psw.services.silverbullet_service import SilverbulletService
        # 避免 lifespan 内的 ping 真去连
        monkeypatch.setattr(
            "psw.main._check_silverbullet_connection",
            lambda: True,
            raising=False,
        )
    except ImportError:
        pass
    yield


# ==================== 协议层 ====================

class TestJsonRpc:
    """直接调用 _handle_rpc 验证协议逻辑。"""

    @pytest.mark.asyncio
    async def test_initialize(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        })
        assert result["jsonrpc"] == "2.0"
        assert result["id"] == 1
        assert result["result"]["protocolVersion"] == "2024-11-05"
        assert result["result"]["capabilities"]["tools"]["listChanged"] is False
        assert result["result"]["serverInfo"]["name"] == "psw-mcp"

    @pytest.mark.asyncio
    async def test_initialize_as_notification(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "method": "initialize",
        })
        # notification 不返回 id
        assert result is None

    @pytest.mark.asyncio
    async def test_notifications_initialized(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "method": "notifications/initialized",
        })
        assert result is None
        # 应被记录到 INITIALIZED_CLIENTS（即使 request_id 为 None 也用 'anon' 标记）
        assert "anon" in mcp_server.INITIALIZED_CLIENTS

    @pytest.mark.asyncio
    async def test_ping(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 5, "method": "ping",
        })
        assert result["result"] == {}

    @pytest.mark.asyncio
    async def test_tools_list(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 2, "method": "tools/list",
        })
        assert "tools" in result["result"]
        tool_names = {t["name"] for t in result["result"]["tools"]}
        assert {"login", "md_query", "md_delete", "md_upsert"} <= tool_names

    @pytest.mark.asyncio
    async def test_method_not_found(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 3, "method": "nonexistent",
        })
        assert result["error"]["code"] == -32601
        assert "nonexistent" in result["error"]["message"]

    @pytest.mark.asyncio
    async def test_notifications_cancelled_accepted(self):
        """MCP 2024-11-05 规范：客户端可发 notifications/cancelled 取消某 requestId。"""
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "method": "notifications/cancelled",
            "params": {"requestId": 99, "reason": "user requested"},
        })
        # notification 不返回响应
        assert result is None

    @pytest.mark.asyncio
    async def test_notifications_cancelled_without_params(self):
        """无 params 时不报错（边界容错）。"""
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "method": "notifications/cancelled",
        })
        assert result is None

    @pytest.mark.asyncio
    async def test_invalid_method_type(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 4, "method": 123,
        })
        assert result["error"]["code"] == -32600

    @pytest.mark.asyncio
    async def test_tools_call_missing_name(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {},
        })
        assert result["error"]["code"] == -32602

    @pytest.mark.asyncio
    async def test_tools_call_unknown_tool(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 7, "method": "tools/call",
            "params": {"name": "no_such_tool", "arguments": {}},
        })
        assert result["error"]["code"] == -32602
        assert "no_such_tool" in result["error"]["message"]

    @pytest.mark.asyncio
    async def test_tools_call_business_error_sets_iserror_true(self):
        """MCP 2024-11-05 规范要求业务错误 isError=True。"""
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 8, "method": "tools/call",
            "params": {
                "name": "md_query",
                "arguments": {"path": "psw/notes/api"},
            },
        })
        assert result["result"]["isError"] is True
        content = result["result"]["content"][0]["text"]
        import json
        parsed = json.loads(content)
        assert "error" in parsed


# ==================== 响应结构 ====================

class TestResponseFormat:
    @pytest.mark.asyncio
    async def test_result_format(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 1, "method": "ping",
        })
        assert set(result.keys()) == {"jsonrpc", "id", "result"}
        assert result["jsonrpc"] == "2.0"
        assert result["id"] == 1

    @pytest.mark.asyncio
    async def test_error_format(self):
        result = await mcp_server._handle_rpc({
            "jsonrpc": "2.0", "id": 99, "method": "nope",
        })
        assert set(result.keys()) == {"jsonrpc", "id", "error"}
        assert result["error"]["code"] == -32601
        assert "message" in result["error"]
        # data 字段可选


# ==================== Auth Token 注入 ====================

class TestAuthInjection:
    def test_injects_into_single_request(self):
        from starlette.requests import Request

        body = {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {
                "name": "md_query",
                "arguments": {"path": "psw/notes/api", "title": "x"},
            },
        }
        # 用最简方式构造 Request
        scope = {
            "type": "http", "method": "POST", "path": "/",
            "headers": [(b"authorization", b"Bearer test-token")],
            "query_string": b"",
        }
        req = Request(scope=scope)

        mcp_server._inject_auth_token(req, body)
        assert body["params"]["arguments"]["token"] == "test-token"

    def test_does_not_overwrite_existing_token(self):
        from starlette.requests import Request

        body = {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {
                "name": "md_query",
                "arguments": {"path": "psw/notes/api", "token": "existing"},
            },
        }
        scope = {
            "type": "http", "method": "POST", "path": "/",
            "headers": [(b"authorization", b"Bearer header-token")],
            "query_string": b"",
        }
        req = Request(scope=scope)
        mcp_server._inject_auth_token(req, body)
        # 已存在的 token 优先
        assert body["params"]["arguments"]["token"] == "existing"

    def test_injects_into_batch_request(self):
        from starlette.requests import Request

        body = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "md_query", "arguments": {"path": "a/b/c"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "md_upsert", "arguments": {"path": "a/b/c", "title": "t", "content": "x"}}},
        ]
        scope = {
            "type": "http", "method": "POST", "path": "/",
            "headers": [(b"authorization", b"Bearer batch-token")],
            "query_string": b"",
        }
        req = Request(scope=scope)
        mcp_server._inject_auth_token(req, body)
        # 批量请求中两个都注入了
        assert body[0]["params"]["arguments"]["token"] == "batch-token"
        assert body[1]["params"]["arguments"]["token"] == "batch-token"

    def test_ignores_non_tools_call(self):
        from starlette.requests import Request

        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        scope = {
            "type": "http", "method": "POST", "path": "/",
            "headers": [(b"authorization", b"Bearer x")],
            "query_string": b"",
        }
        req = Request(scope=scope)
        mcp_server._inject_auth_token(req, body)
        # 没有修改 body
        assert "params" not in body

    def test_no_auth_header(self):
        from starlette.requests import Request

        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "md_query", "arguments": {}}}
        scope = {
            "type": "http", "method": "POST", "path": "/",
            "headers": [],
            "query_string": b"",
        }
        req = Request(scope=scope)
        mcp_server._inject_auth_token(req, body)
        assert "token" not in body["params"]["arguments"]


# ==================== SSE 端点（HTTP 层） ====================

class TestSSEEndpoint:
    """直接验证 SSE 端点的内部行为（不依赖 httpx 异步流，避免 ASGI transport 阻塞）。"""

    @pytest.mark.asyncio
    async def test_sse_creates_session(self, monkeypatch, tmp_data_dir):
        """调用路由函数本身，验证 session 创建 + endpoint 事件帧结构。"""
        from fastapi import Request
        from psw.mcp import server as srv

        # 构造 fake request
        scope = {
            "type": "http", "method": "GET", "path": "/mcp",
            "headers": [],
            "query_string": b"",
        }
        req = Request(scope=scope)

        response = await srv.mcp_stream_endpoint(req)
        # StreamingResponse
        assert response.status_code == 200
        sid = response.headers.get("Mcp-Session-Id") or response.headers.get(srv.SESSION_HEADER)
        assert sid is not None
        assert len(sid) > 10

        # 验证 session 真的被创建了
        from psw.mcp.server import SESSIONS
        assert sid in SESSIONS

        # 验证 endpoint 事件帧内容（手动消费 generator）
        gen = response.body_iterator
        first_chunk = await gen.__anext__()
        if hasattr(first_chunk, "decode"):
            first_chunk = first_chunk.decode("utf-8", errors="ignore")
        assert "event: endpoint" in first_chunk
        assert sid in first_chunk

        # 清理
        await srv.mcp_delete(req)

    def test_health_endpoint(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.get("/context/health")
            assert r.status_code == 200
            data = r.json()
            assert data["status"] == "healthy"
            assert "active_sessions" in data

    def test_root_endpoint(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.get("/context/")
            assert r.status_code == 200
            data = r.json()
            assert data["tools"] == 4  # v3 重构：4 个工具（login + md_query + md_delete + md_upsert）

    def test_tools_endpoint_lists_5(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.get("/context/tools")
            assert r.status_code == 200
            names = {t["name"] for t in r.json()["tools"]}
            assert names == {"login", "md_query", "md_delete", "md_upsert"}


# ==================== JSON-RPC over HTTP ====================

class TestJsonRpcOverHttp:
    def test_initialize_over_http(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.post("/context/mcp", json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
            })
            assert r.status_code == 200
            data = r.json()
            assert data["id"] == 1
            assert "serverInfo" in data["result"]

    def test_unknown_method_over_http(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.post("/context/mcp", json={
                "jsonrpc": "2.0", "id": 1, "method": "nope",
            })
            assert r.status_code == 200
            assert r.json()["error"]["code"] == -32601

    def test_batch_request(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.post("/context/mcp", json=[
                {"jsonrpc": "2.0", "id": 1, "method": "ping"},
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            ])
            assert r.status_code == 200
            data = r.json()
            assert len(data) == 2
            assert data[0]["id"] == 1
            assert data[1]["id"] == 2

    def test_parse_error(self, tmp_data_dir):
        from fastapi import FastAPI
        from psw.mcp.server import context_router

        app = FastAPI()
        app.include_router(context_router, prefix="/context")
        with TestClient(app) as client:
            r = client.post("/context/mcp", content="not json", headers={"content-type": "application/json"})
            assert r.status_code == 400
            assert r.json()["error"]["code"] == -32700
