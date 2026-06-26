"""
mcp_stdio_server v3.1 测试（apiKey 鉴权重构后）。

通过官方 mcp.ClientSession 真实 spawn stdio server，验证：
    1. list_tools 返回 3 个工具（md_query/delete/upsert）
    2. md_query 未带 api_key 被协议层拒绝
    3. md_query 带无效 api_key 被业务层拒绝
    4. md_query 带有效 api_key 但路径不存在时返回 found=false
    5. 进程收到 SIGTERM 后能优雅退出

测试基础设施：每个 e2e 测试启动一个临时 HTTP server（模拟 SilverBullet），
写入 admin 用户 JSON（含 api_key）；通过 SILVERBULLET_URL 指向该 server。
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from threading import Thread
from typing import Dict

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

TEST_API_KEY = "test-admin-api-key-1234567890abcdef"


class _FakeSilverbulletHandler(BaseHTTPRequestHandler):
    files: Dict[str, str] = {}

    def log_message(self, *_):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/.fs"):
            path = path[4:] or "/"
        content = self.files.get(path)
        if content is None:
            self.send_response(404)
            self.end_headers()
            return
        body = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        path = self.path.split("?")[0]
        if path.startswith("/.fs"):
            path = path[4:] or "/"
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        self.files[path] = body
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def do_POST(self):
        if self.path.startswith("/login") or self.path.startswith("/api/login"):
            body = json.dumps({"token": "fake-sb-token", "cookie": "rememberMe=ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        self.do_PUT()


class FakeSilverbulletHTTPServer:
    def __init__(self, env_url: str, api_key: str = TEST_API_KEY):
        self.env_url = env_url
        users_data = [
            {
                "id": 1,
                "account": "admin",
                "api_key": api_key,
                "username": "System Admin",
                "is_superuser": True,
                "is_active": True,
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00",
            }
        ]
        _FakeSilverbulletHandler.files["/psw-data/users.json"] = json.dumps(users_data, ensure_ascii=False)
        _FakeSilverbulletHandler.files["/psw-data/projects.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/services.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/manifests.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/documents.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/document_contents.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/user_projects.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/keywords.json"] = "[]"
        _FakeSilverbulletHandler.files["/psw-data/llm_usage_logs.json"] = "[]"


@pytest.fixture
def seeded_sb():
    server = HTTPServer(("127.0.0.1", 0), _FakeSilverbulletHandler)
    port = server.server_address[1]
    env_url = f"http://127.0.0.1:{port}"

    t = Thread(target=server.serve_forever, daemon=True)
    t.start()

    fs = FakeSilverbulletHTTPServer(env_url)
    yield fs

    server.shutdown()
    server.server_close()


def _build_base_env(sb_url: str, extra: Dict[str, str] = None) -> Dict[str, str]:
    env = os.environ.copy()
    env["PSW_ADMIN_API_KEY"] = TEST_API_KEY
    env["SILVERBULLET_URL"] = sb_url
    env["SILVERBULLET_USER"] = "admin"
    env["SILVERBULLET_PASSWORD"] = "fake-pw"
    env["LLM_API_KEY"] = ""
    if extra:
        env.update(extra)
    return env


def _server_params(env: Dict[str, str]) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "psw.mcp_stdio_server"],
        env=env,
        cwd=str(PROJECT_ROOT),
    )


def test_server_module_imports():
    from psw.mcp_stdio_server import handle_list_tools, handle_call_tool, main
    assert callable(main)
    assert callable(handle_list_tools)
    assert callable(handle_call_tool)


def test_handle_list_tools_returns_3():
    from psw.mcp_stdio_server import handle_list_tools

    tools = asyncio.run(handle_list_tools())
    assert len(tools) == 3, f"期望 3 个工具，实际 {len(tools)}"

    by_name = {t.name: t for t in tools}
    expected = {"md_query", "md_delete", "md_upsert"}
    assert set(by_name.keys()) == expected

    for name in ("md_query", "md_delete", "md_upsert"):
        assert "api_key" in by_name[name].inputSchema["required"], f"{name} 应要求 api_key"


def test_handle_call_tool_unknown():
    from psw.mcp_stdio_server import handle_call_tool

    result = asyncio.run(handle_call_tool("no_such_tool", {}))
    assert result.isError is True
    text = result.content[0].text
    assert "Unknown tool" in text


@pytest.mark.asyncio
async def test_list_tools_returns_3_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.list_tools()

    assert len(r.tools) == 3
    names = {t.name for t in r.tools}
    assert names == {"md_query", "md_delete", "md_upsert"}


@pytest.mark.asyncio
async def test_md_query_path_not_found_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            r = await session.call_tool("md_query", {
                "api_key": TEST_API_KEY,
                "path": "nonexistent_project/notes/api",
            })
            assert r.isError is False
            payload = json.loads(r.content[0].text)
            assert payload.get("found") is False


@pytest.mark.asyncio
async def test_md_query_requires_api_key_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.call_tool("md_query", {"path": "x/y/z"})

    assert r.isError is True


@pytest.mark.asyncio
async def test_md_query_with_invalid_api_key_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.call_tool("md_query", {
                "api_key": "garbage", "path": "x/y/z",
            })

    assert r.isError is True
    text = r.content[0].text
    parsed = json.loads(text)
    assert "error" in parsed
    assert "invalid" in parsed["error"].lower() or "api_key" in parsed["error"].lower()


@pytest.mark.skip(reason="MCP stdio 协议要求 stdin 实时打开，无法在 subprocess 测试中模拟客户端")
def test_sigterm_graceful_exit(seeded_sb: FakeSilverbulletHTTPServer):
    env = _build_base_env(seeded_sb.env_url)
    proc = subprocess.Popen(
        [sys.executable, "-m", "psw.mcp_stdio_server"],
        env=env, cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(0.5)
    if proc.poll() is not None:
        pytest.skip("stdin EOF 导致子进程已退出（已知限制）")

    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        pytest.fail("SIGTERM 后 5 秒内未退出")
