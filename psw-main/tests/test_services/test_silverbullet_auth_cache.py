"""SilverbulletService 认证缓存与单例测试。

覆盖：
1. 单例：get_instance() 始终返回同一对象
2. 缓存：首次 _ensure_session 触发 1 次 auth，后续复用
3. 失效：invalidate() 强制下次重新 auth
4. 过期：手动调小 ttl 后第二次触发 auth
5. 并发：多个并发 _ensure_session 只触发 1 次 auth
6. 401 重试：第一次 401 后失效 + 重认证 + 重试 1 次
"""

import asyncio
import time
from types import SimpleNamespace
from typing import Any, List
from unittest.mock import AsyncMock

import pytest
from httpx import Cookies

from psw.config import settings
from psw.services.silverbullet_service import (
    SilverbulletService,
    _session_state,
)


@pytest.fixture(autouse=True)
def _reset_session_state():
    """每个测试前清空 session 缓存，确保测试隔离。"""
    SilverbulletService.invalidate()
    yield
    SilverbulletService.invalidate()


class TestSingleton:
    def test_get_instance_returns_same_object(self):
        a = SilverbulletService.get_instance()
        b = SilverbulletService.get_instance()
        assert a is b, "get_instance must return process-level singleton"

    def test_constructor_also_returns_singleton(self):
        a = SilverbulletService()
        b = SilverbulletService.get_instance()
        assert a is b, "Constructor and get_instance must share singleton"


class TestSessionCache:
    async def test_first_ensure_session_triggers_auth(self, monkeypatch):
        call_count = 0

        async def fake_auth(cls):
            nonlocal call_count
            call_count += 1
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        cookies = await SilverbulletService._ensure_session()
        assert call_count == 1
        assert cookies is _session_state["cookies"]

    async def test_second_ensure_session_reuses_cache(self, monkeypatch):
        call_count = 0

        async def fake_auth(cls):
            nonlocal call_count
            call_count += 1
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        await SilverbulletService._ensure_session()
        await SilverbulletService._ensure_session()
        await SilverbulletService._ensure_session()
        assert call_count == 1, "Subsequent _ensure_session must reuse cached cookies"

    async def test_invalidate_clears_session(self, monkeypatch):
        async def fake_auth(cls):
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        await SilverbulletService._ensure_session()
        assert _session_state["cookies"] is not None
        SilverbulletService.invalidate()
        assert _session_state["cookies"] is None
        assert _session_state["expires_at"] == 0.0

    async def test_session_expires_after_ttl(self, monkeypatch):
        call_count = 0

        async def fake_auth(cls):
            nonlocal call_count
            call_count += 1
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        await SilverbulletService._ensure_session()
        # 强制过期
        _session_state["expires_at"] = time.monotonic() - 1
        await SilverbulletService._ensure_session()
        assert call_count == 2, "Expired session must trigger re-auth"

    async def test_concurrent_first_auth_only_once(self, monkeypatch):
        call_count = 0
        started = asyncio.Event()

        async def fake_auth(cls):
            nonlocal call_count
            call_count += 1
            await started.wait()
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        tasks = [asyncio.create_task(SilverbulletService._ensure_session()) for _ in range(10)]
        started.set()
        await asyncio.gather(*tasks)
        assert call_count == 1, (
            f"10 concurrent _ensure_session should trigger only 1 auth, got {call_count}"
        )


class TestRetryOn401:
    async def test_retry_on_401_re_authenticates_once(self, monkeypatch):
        """第一次 401 → 失效 → 第二次成功。共 2 次 auth, 2 次 HTTP 请求。"""
        # 通过 _do_request_with_retry 验证
        call_count = 0
        first_attempt = True

        async def fake_auth(cls):
            nonlocal call_count
            call_count += 1
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        # 模拟 _do_request_with_retry: 第一次 401, 第二次 200
        attempt = {"n": 0}

        async def fake_request(*args, **kwargs):
            attempt["n"] += 1
            if attempt["n"] == 1:
                return SimpleNamespace(status_code=401, text="unauth")
            return SimpleNamespace(status_code=200, text="OK", json=lambda: [])

        # Patch _do_request_with_retry to use our fake_request
        # 这里直接 patch httpx.AsyncClient
        from psw.services import silverbullet_service as sb_mod

        captured: List[Any] = []

        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def request(self, method, url, **kw):
                captured.append((method, url))
                resp = await fake_request(method, url, **kw)
                return resp

        monkeypatch.setattr(sb_mod.httpx, "AsyncClient", FakeClient)

        svc = SilverbulletService.get_instance()
        svc.base_url = "https://sb.test"
        result = await svc.list_files()

        assert attempt["n"] == 2, f"Should have 2 attempts (401 + retry), got {attempt['n']}"
        assert result == [], "Second attempt returns []"
        assert call_count == 2, (
            f"401 should trigger re-auth, expected 2 auth calls, got {call_count}"
        )
        assert len(captured) == 2, "Should have 2 actual HTTP requests"

    async def test_no_retry_on_200(self, monkeypatch):
        attempt = {"n": 0}

        async def fake_auth(cls):
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        from psw.services import silverbullet_service as sb_mod

        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def request(self, method, url, **kw):
                attempt["n"] += 1
                return SimpleNamespace(status_code=200, text="[]", json=lambda: [])

        monkeypatch.setattr(sb_mod.httpx, "AsyncClient", FakeClient)

        svc = SilverbulletService.get_instance()
        svc.base_url = "https://sb.test"
        await svc.list_files()
        await svc.list_files()
        assert attempt["n"] == 2, (
            f"Two list_files calls = 2 HTTP requests, no retry on 200. Got {attempt['n']}"
        )

    async def test_no_retry_on_404(self, monkeypatch):
        attempt = {"n": 0}

        async def fake_auth(cls):
            return Cookies()

        monkeypatch.setattr(SilverbulletService, "_authenticate", classmethod(fake_auth))

        from psw.services import silverbullet_service as sb_mod

        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def request(self, method, url, **kw):
                attempt["n"] += 1
                return SimpleNamespace(status_code=404, text="not found")

        monkeypatch.setattr(sb_mod.httpx, "AsyncClient", FakeClient)

        svc = SilverbulletService.get_instance()
        svc.base_url = "https://sb.test"
        result = await svc.read_file("/psw-data/missing.json")
        assert result is None
        assert attempt["n"] == 1, "404 should NOT trigger retry"


class TestConfigIntegration:
    def test_default_ttl_is_23_hours(self):
        """默认 23h 比 cookie 有效期 (24h) 短 1h 留缓冲。"""
        assert settings.SILVERBULLET_AUTH_CACHE_TTL_HOURS == 23
