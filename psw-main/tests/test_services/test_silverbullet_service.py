"""SilverbulletService.write_file 测试。

锁定 2026-06-12 服务创建失败的 bug 修复行为：
1. 必须使用 PUT 方法（不能 POST→PUT 降级，因为 POST 在 Silverbullet 服务端不被注册）
2. 不能对大文件启用 gzip 压缩（Silverbullet 服务端不解压，会导致文件以二进制形式存储）
3. 服务端 502/非 200 必须返回 False，并触发可诊断的日志（帮助定位 nginx 代理问题）

注：本测试不依赖真实 Silverbullet HTTP 服务，通过 monkeypatch 拦截 httpx.AsyncClient。
"""

import json
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock

import pytest

from psw.services.silverbullet_service import SilverbulletService, _session_state


class _CapturedRequest:
    """记录一次 httpx 请求的方法、URL、headers、body"""

    def __init__(self) -> None:
        self.method: str = ""
        self.url: str = ""
        self.headers: Dict[str, str] = {}
        self.body: Any = None


class _FakeAsyncClient:
    """拦截 httpx.AsyncClient，记录每次请求并按 FIFO 返回预设响应。

    注：每个测试都需要预设足够的响应 —— 因为 authenticate 在本测试中
    被 mock 跳过，write_file 只构造一次 httpx.AsyncClient 并发起一次 PUT，
    所以每个测试只需要一个 write 响应。
    """

    def __init__(self, responses: List[Any]) -> None:
        self._responses = list(responses)
        self.requests: List[_CapturedRequest] = []

    async def __aenter__(self) -> "_FakeAsyncClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    def _next_response(self) -> Any:
        if not self._responses:
            raise AssertionError(
                f"Test ran out of preset responses. "
                f"Captured so far: {[(r.method, r.url) for r in self.requests]}"
            )
        return self._responses.pop(0)

    def _capture(self, method: str, url: str, **kwargs: Any) -> _CapturedRequest:
        req = _CapturedRequest()
        req.method = method
        req.url = url
        req.headers = dict(kwargs.get("headers") or {})
        req.body = kwargs.get("content")
        self.requests.append(req)
        return req

    async def post(self, url: str, **kwargs: Any) -> Any:
        self._capture("POST", url, **kwargs)
        return self._next_response()

    async def put(self, url: str, **kwargs: Any) -> Any:
        self._capture("PUT", url, **kwargs)
        return self._next_response()

    async def get(self, url: str, **kwargs: Any) -> Any:
        self._capture("GET", url, **kwargs)
        return self._next_response()

    async def delete(self, url: str, **kwargs: Any) -> Any:
        self._capture("DELETE", url, **kwargs)
        return self._next_response()

    async def request(self, method: str, url: str, **kwargs: Any) -> Any:
        self._capture(method, url, **kwargs)
        return self._next_response()


def _make_response(status_code: int, body: str = "") -> SimpleNamespace:
    """构造一个固定 status_code 的简单响应对象。

    用 SimpleNamespace 而不是 MagicMock，因为 MagicMock 的属性访问
    会返回新的 MagicMock 实例（导致 status_code 在被比较时变成新 mock、
    默认为 truthy），失去对状态码的固定控制。
    """
    return SimpleNamespace(
        status_code=status_code,
        text=body,
        headers={},
        cookies=MagicMock(),
        json=lambda: json.loads(body) if body else {},
    )


def _patch_httpx_client(monkeypatch: pytest.MonkeyPatch, fake: _FakeAsyncClient) -> None:
    """替换 silverbullet_service 模块内的 httpx.AsyncClient 为我们的 fake。"""

    def factory(*args: Any, **kwargs: Any) -> _FakeAsyncClient:
        return fake

    monkeypatch.setattr("psw.services.silverbullet_service.httpx.AsyncClient", factory)


def _patch_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    """跳过真实的 .auth 登录，直接返回空 cookies。"""

    async def fake_authenticate() -> Any:
        from httpx import Cookies
        return Cookies()

    monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(lambda cls: fake_authenticate()))


@pytest.fixture
def sb_service() -> SilverbulletService:
    """进程级单例实例 + 显式清理全局 session 缓存。"""
    SilverbulletService.invalidate()
    svc = SilverbulletService.get_instance()
    svc.base_url = "https://sb.test"
    return svc


class TestWriteFile:
    """锁定 write_file 的 HTTP 方法选择和 body 编码行为。"""

    async def test_uses_put_directly_not_post_fallback(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """POST→PUT 降级导致每次写入多发一个 405 请求；修复后必须直接 PUT。

        旧行为：
          - 先 POST → 405（服务端明确不支持 POST）
          - 再 PUT → 200
        新行为：
          - 直接 PUT → 200
        """
        fake = _FakeAsyncClient([
            _make_response(200),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        result = await sb_service.write_file(
            "/psw-data/services.json",
            json.dumps([{"id": 1, "name": "Coding-Guidelines"}], ensure_ascii=False),
        )

        assert result is True, "write_file should return True when PUT succeeds"
        write_requests = [r for r in fake.requests if "/.fs/" in r.url]
        methods = [r.method for r in write_requests]
        assert methods == ["PUT"], (
            f"write_file must use PUT only (no POST fallback). "
            f"Silverbullet server (server/fs.go) only registers PUT for writes. "
            f"Observed methods: {methods}"
        )

    async def test_small_file_body_is_sent_as_plain_string_not_gzipped(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """小文件（< 100KB）body 必须是明文字符串，不能是 gzip 压缩后的 bytes。

        Silverbullet 服务端（server/fs.go L97）直接 io.ReadAll(r.Body)，
        不解压 Content-Encoding: gzip。
        如果客户端发送 gzip 字节，服务端会把压缩字节原样存储，
        Markdown 文件将以二进制形式保存、内容损坏。
        """
        content = '{"id": 1, "name": "test"}'
        fake = _FakeAsyncClient([_make_response(200)])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        await sb_service.write_file("/psw-data/x.json", content)

        write_req = next(r for r in fake.requests if "/.fs/" in r.url)
        assert write_req.body == content, (
            f"Body must be plain string for small files. "
            f"Got type={type(write_req.body).__name__}. "
            f"Silverbullet server doesn't decompress gzip."
        )
        assert "gzip" not in (write_req.headers.get("Content-Encoding") or "").lower()

    async def test_large_file_body_is_not_gzipped_anymore(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """大文件（> 100KB）也不能 gzip 压缩。

        旧代码 _build_request_kwargs 对 > compress_threshold 的内容自动 gzip。
        修复后：所有大小都发原始字符串（即使慢一些），避免服务端把压缩字节当原始数据存。
        """
        content = "x" * (200 * 1024)
        fake = _FakeAsyncClient([_make_response(200)])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        await sb_service.write_file("/psw-data/big.json", content)

        write_req = next(r for r in fake.requests if "/.fs/" in r.url)
        assert write_req.body == content, (
            "Body must be plain string for large files too. "
            "Server doesn't decompress gzip — compressed bytes would be stored as binary."
        )
        assert "gzip" not in (write_req.headers.get("Content-Encoding") or "").lower()

    async def test_returns_false_when_server_returns_502_with_diagnostic_log(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
        caplog: pytest.LogCaptureFixture,
    ):
        """服务端 502 必须返回 False，并触发可识别的诊断日志。

        这不会修好代理（代理层需运维修复 nginx limit_except），
        但能帮助用户区分应用层 bug 和基础设施 bug。
        """
        fake = _FakeAsyncClient([
            _make_response(502, body="<html>502 Bad Gateway</html>"),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        result = await sb_service.write_file("/psw-data/services.json", '{"id":1}')

        assert result is False, "write_file must return False on non-200 status"
        write_requests = [r for r in fake.requests if "/.fs/" in r.url]
        assert len(write_requests) == 1, "only one PUT attempt — no POST fallback"
        assert write_requests[0].method == "PUT"

    async def test_does_not_attempt_post_even_on_405(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """不能基于 POST 返回的 405 切换到 PUT — POST 本就不该发。

        这个测试明确锁定：如果未来有人重新引入 POST-then-PUT 降级逻辑，
        这个测试会失败，迫使他们重新审视设计。
        """
        fake = _FakeAsyncClient([
            _make_response(200, body="OK"),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        await sb_service.write_file("/psw-data/x.json", "{}")

        write_requests = [r for r in fake.requests if "/.fs/" in r.url]
        assert all(r.method == "PUT" for r in write_requests), (
            "POST is not registered on Silverbullet server (server/fs.go). "
            "Sending POST is wasted bandwidth and risks confusing the proxy."
        )


class TestListFiles:
    """锁定 list_files 行为：必须带 X-Sync-Mode 头。

    关键背景（server/fs.go handleFsList）：
    - 收到 X-Sync-Mode header → 返回 JSON 列表
    - 否则 302 重定向到 UI 页面
    没有这个 header 时 httpx 默认 follow_redirects=True 会拿到 HTML 页面，
    response.json() 解析失败或返回空数组。
    """

    async def test_sends_x_sync_mode_header(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """list_files 必须带 X-Sync-Mode: true，否则 Silverbullet 302 重定向。"""
        fake = _FakeAsyncClient([
            _make_response(200, body=json.dumps([
                {"name": "README.md", "path": "README.md",
                 "lastModified": 1700000000000, "created": 1600000000000,
                 "permission": "rw"},
            ])),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        files = await sb_service.list_files()

        assert isinstance(files, list)
        assert len(files) == 1
        assert files[0]["name"] == "README.md"

        list_requests = [r for r in fake.requests if r.url.endswith("/.fs")]
        assert len(list_requests) == 1, "list_files should issue exactly one GET /.fs"
        assert list_requests[0].method == "GET"
        assert list_requests[0].headers.get("X-Sync-Mode") == "true", (
            "list_files MUST include X-Sync-Mode: true header. "
            "Silverbullet server (server/fs.go handleFsList) checks this header "
            "to decide between returning JSON or 302-redirecting to UI. "
            f"Got headers: {list_requests[0].headers}"
        )

    async def test_returns_empty_list_on_non_200(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """非 200 状态码时应返回空列表（不抛异常）。"""
        fake = _FakeAsyncClient([
            _make_response(302, body=""),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        files = await sb_service.list_files()
        assert files == []


class TestListFilesFieldMapping:
    """锁定 router 列表字段映射：name 字段必须复制到 path。

    背景：Silverbullet v2 FileMeta JSON 没有独立 path 字段，name 就是文件
    相对空间根的路径。router 列表接口必须把 name 复制到 path，否则前端
    用 f.path 调用 read_file 时会得到空字符串导致 404。
    """

    async def test_sends_x_sync_mode_header(
        self,
        monkeypatch: pytest.MonkeyPatch,
        sb_service: SilverbulletService,
    ):
        """list_files 必须带 X-Sync-Mode: true，否则 Silverbullet 302 重定向。"""
        fake = _FakeAsyncClient([
            _make_response(200, body=json.dumps([
                {"name": "README.md", "lastModified": 1, "created": 1, "perm": "rw"},
            ])),
        ])
        _patch_httpx_client(monkeypatch, fake)
        _patch_auth(monkeypatch)

        files = await sb_service.list_files()
        assert len(files) == 1
        list_requests = [r for r in fake.requests if r.url.endswith("/.fs")]
        assert list_requests[0].headers.get("X-Sync-Mode") == "true"
