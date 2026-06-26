"""UserService apiKey 功能测试。"""

import pytest

from psw.services.user_service import UserService


class TestGenerateApiKey:
    def test_generates_url_safe_string(self):
        key = UserService.generate_api_key()
        assert isinstance(key, str)
        assert len(key) >= 32
        assert all(c.isalnum() or c in "-_" for c in key)

    def test_generates_unique_keys(self):
        keys = {UserService.generate_api_key() for _ in range(50)}
        assert len(keys) == 50


class TestAuthenticateByApiKey:
    @pytest.mark.asyncio
    async def test_empty_key_returns_none(self):
        svc = UserService()
        assert await svc.authenticate_by_api_key("") is None

    @pytest.mark.asyncio
    async def test_none_key_returns_none(self):
        svc = UserService()
        assert await svc.authenticate_by_api_key(None) is None

    @pytest.mark.asyncio
    async def test_nonexistent_key_returns_none(self):
        svc = UserService()
        assert await svc.authenticate_by_api_key("nonexistent-key-abcde") is None
