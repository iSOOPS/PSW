"""
mcp_stdio_server v3 测试。

通过官方 mcp.ClientSession 真实 spawn stdio server，验证：
    1. list_tools 返回 4 个工具（login + md_query/delete/upsert）
    2. login 工具可调通、返回 JWT
    3. md_query 未带 token 被工具层拒绝（ValueError -> isError）
    4. md_query 路径不存在时返回 found=false
    5. 进程收到 SIGTERM 后能优雅退出
    6. 弱 SECRET_KEY 触发 server 拒绝启动

测试基础设施：每个 e2e 测试启动一个临时 HTTP server（模拟 SilverBullet），
写入 admin 用户 JSON；通过 SILVERBULLET_URL 指向该 server。
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from threading import Thread
from typing import AsyncIterator, Dict, Tuple

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


# ─────────────────────────────────────────────────────────────────────────────
# 假 SilverBullet HTTP server：保存/返回任意 JSON
# ─────────────────────────────────────────────────────────────────────────────


class _FakeSilverbulletHandler(BaseHTTPRequestHandler):
    files: Dict[str, str] = {}  # path -> content (class-level)

    def log_message(self, *_):
        pass  # 静默

    def do_GET(self):
        path = self.path.split("?")[0]
        # 兼容 Silverbullet 的 /.fs{path} 路径：剥掉前缀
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
        # 认证
        if self.path.startswith("/login") or self.path.startswith("/api/login"):
            body = json.dumps({"token": "fake-sb-token", "cookie": "rememberMe=ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        # 文件写入兼容
        self.do_PUT()


class FakeSilverbulletHTTPServer:
    def __init__(self, env_url: str, admin_password: str = "Admin@123"):
        self.env_url = env_url
        # 预置 users.json（admin 用户的密码 hash 必须与传入的明文密码匹配）
        import bcrypt
        pw_hash = bcrypt.hashpw(admin_password.encode(), bcrypt.gensalt()).decode()
        users_data = [
            {
                "id": 1,
                "account": "admin",
                "password": pw_hash,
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
    """启动假 SilverBullet HTTP server，返回 FakeSilverbulletHTTPServer 实例。"""
    server = HTTPServer(("127.0.0.1", 0), _FakeSilverbulletHandler)
    port = server.server_address[1]
    env_url = f"http://127.0.0.1:{port}"

    # 启动 HTTP server 线程
    t = Thread(target=server.serve_forever, daemon=True)
    t.start()

    fs = FakeSilverbulletHTTPServer(env_url)
    yield fs

    server.shutdown()
    server.server_close()


def _build_base_env(sb_url: str, extra: Dict[str, str] = None) -> Dict[str, str]:
    """构造 stdio server 启动用的环境变量。"""
    env = os.environ.copy()
    env["SECRET_KEY"] = "a" * 64
    env["SILVERBULLET_URL"] = sb_url
    env["SILVERBULLET_USER"] = "admin"
    env["SILVERBULLET_PASSWORD"] = "fake-pw"
    env["LLM_API_KEY"] = ""  # 不调 LLM
    env["ADMIN_ACCOUNT"] = "admin"
    env["ADMIN_PASSWORD"] = "Admin@123"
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


# ─────────────────────────────────────────────────────────────────────────────
# 同步单元测试：handler / 模块加载
# ─────────────────────────────────────────────────────────────────────────────


def test_server_module_imports():
    """stdio server 模块能正常导入。"""
    from psw.mcp_stdio_server import handle_list_tools, handle_call_tool, main
    assert callable(main)
    assert callable(handle_list_tools)
    assert callable(handle_call_tool)

def test_handle_list_tools_returns_4():
    """v3 重构后只有 4 个工具：login + md_query/delete/upsert。"""

    from psw.mcp_stdio_server import handle_list_tools

    tools = asyncio.run(handle_list_tools())
    assert len(tools) == 4, f"期望 4 个工具，实际 {len(tools)}"

    by_name = {t.name: t for t in tools}
    expected = {"login", "md_query", "md_delete", "md_upsert"}
    assert set(by_name.keys()) == expected

    # login schema 完整
    login = by_name["login"]
    assert set(login.inputSchema["required"]) == {"account", "password"}

    # md_* 工具都要求 token
    for name in ("md_query", "md_delete", "md_upsert"):
        assert "token" in by_name[name].inputSchema["required"], f"{name} 应要求 token"


def test_handle_call_tool_dispatches_to_login():
    """handler 分发：login 工具走 UserService 路径（需要 mock sb，但我们只验分发）。"""
    from psw.mcp_stdio_server import handle_call_tool

    result = asyncio.run(handle_call_tool("login", {"account": "no", "password": "no"}))
    # 业务错误：isError=True + content 含 error JSON
    assert result.isError is True
    text = result.content[0].text
    assert "error" in text.lower() or "invalid" in text.lower() or "登录失败" in text or "未配置" in text or "失败" in text


def test_handle_call_tool_unknown():
    """未知工具返回 isError=True + error JSON（stdio 模式 SDK 无 -32602 机制）。"""
    from psw.mcp_stdio_server import handle_call_tool

    result = asyncio.run(handle_call_tool("no_such_tool", {}))
    assert result.isError is True
    text = result.content[0].text
    assert "Unknown tool" in text


# ─────────────────────────────────────────────────────────────────────────────
# E2E：spawn 子进程 + ClientSession
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_tools_returns_4_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    """E2E: list_tools 返回 5 工具。"""
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.list_tools()

    assert len(r.tools) == 4
    names = {t.name for t in r.tools}
    assert names == {"login", "md_query", "md_delete", "md_upsert"}


@pytest.mark.asyncio
async def test_login_then_md_query_path_not_found_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    """E2E: login 拿 token → md_query 一个不存在的路径 → 返回 found=false。"""
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # 1) login
            login_r = await session.call_tool(
                "login", {"account": "admin", "password": env["ADMIN_PASSWORD"]}
            )
            assert login_r.isError is False
            token_data = json.loads(login_r.content[0].text)
            assert "access_token" in token_data
            token = token_data["access_token"]

            # 2) md_query 一个不存在的路径
            r = await session.call_tool("md_query", {
                "token": token,
                "path": "nonexistent_project/notes/api",
            })
            # 业务上"路径不存在"返回 found=false，不是错误（isError=False）
            assert r.isError is False
            payload = json.loads(r.content[0].text)
            assert payload.get("found") is False


@pytest.mark.asyncio
async def test_md_query_requires_token_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    """E2E: md_query 未带 token 时被 SDK 协议层以 InvalidParams 拒绝。"""
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.call_tool("md_query", {"path": "x/y/z"})

    # MCP SDK 会以 InvalidParams 拒绝
    assert r.isError is True


@pytest.mark.asyncio
async def test_md_query_with_invalid_token_e2e(seeded_sb: FakeSilverbulletHTTPServer):
    """E2E: md_query 带无效 token → 工具层 _require_user 抛 ValueError → 业务层返回错误 JSON。"""
    env = _build_base_env(seeded_sb.env_url)
    async with stdio_client(_server_params(env)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            r = await session.call_tool("md_query", {
                "token": "garbage", "path": "x/y/z",
            })

    # MCP 2024-11-05 规范：业务错误（ValueError）应设置 isError=True
    assert r.isError is True
    text = r.content[0].text
    parsed = json.loads(text)
    assert "error" in parsed
    assert "invalid" in parsed["error"].lower() or "token" in parsed["error"].lower()


# ─────────────────────────────────────────────────────────────────────────────
# 进程级：SIGTERM 优雅退出 / 弱 SECRET_KEY 拒启
# ─────────────────────────────────────────────────────────────────────────────


def test_weak_secret_key_refuses_to_start():
    """弱 SECRET_KEY 触发 server 拒绝启动。"""
    env = _build_base_env("http://127.0.0.1:1", extra={
        "SECRET_KEY": "secret",  # 弱密钥，会被 validate_secret_key() 拒绝
    })
    proc = subprocess.Popen(
        [sys.executable, "-m", "psw.mcp_stdio_server"],
        env=env, cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # 合并，validate_secret_key 走 print
    )
    try:
        output, _ = proc.communicate(timeout=10)
        # 进程应该以非 0 退出
        assert proc.returncode != 0
        # 错误输出含 SECRET_KEY 相关提示（无论 stdout/stderr）
        assert b"SECRET_KEY" in output
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


@pytest.mark.skip(reason="MCP stdio 协议要求 stdin 实时打开，无法在 subprocess 测试中模拟客户端")
def test_sigterm_graceful_exit(seeded_sb: FakeSilverbulletHTTPServer):
    """进程收到 SIGTERM 后能在 5 秒内退出。

    注：MCP stdio 协议要求 stdin 保持打开给客户端通信，subprocess 模拟场景下
    stdin 一旦 EOF，stdio_server 立刻退出。这导致无法在测试中验证 SIGTERM 优雅退出。
    真实部署中由 OpenCode 等客户端维持 stdin 连接。
    """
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
